"""Indicadores de uso do IterBot para a gestão da universidade.

Tudo aqui é agregado: nenhuma função devolve RA, e-mail, telefone ou texto de
conversa. As consultas a vagas vêm das mensagens que o bot enviou
(``InteractionLog``), porque só a busca online grava ``JobSearchLog`` — e quase
todo ``JobSearchLog`` é da coleta diária automática, não de aluno.
"""

from collections import Counter
from collections.abc import Iterable
from datetime import date, timedelta
from typing import Any

from django.db.models import Avg, Count, Max, Q, QuerySet
from django.db.models.functions import ExtractHour, TruncDate
from django.utils import timezone

from apps.bot.messages import BOT_MESSAGES, MessageTemplate
from apps.bot.models import BotActionLog, BotHealthCheck, BotMessage, InteractionLog
from apps.courses.models import Course
from apps.jobs.models import (
    ApplicationStatus,
    Company,
    CompanyStatus,
    DailyJob,
    Job,
    JobApplication,
    JobStatus,
)
from apps.users.models import UserProfile
from apps.users.services import student_test_email_q

DIAS_VAGAS_ONLINE = 7  # a coleta guarda as vagas online por 7 dias
MAX_BARRAS = 31
TOP_N = 8

# Mensagem que o bot envia quando o aluno usa cada recurso de consulta a vagas.
CONSULTAS: dict[str, tuple[MessageTemplate, ...]] = {
    "Buscar vagas (online)": (BOT_MESSAGES.search.searching_jobs,),
    "Review de vagas": (BOT_MESSAGES.review.searching_review,),
    "Vagas do meu curso (locais)": (
        BOT_MESSAGES.local_jobs.list_intro,
        BOT_MESSAGES.local_jobs.empty,
    ),
}

FONTES = {"indeed": "Indeed", "linkedin": "LinkedIn", "adzuna": "Adzuna", "glassdoor": "Glassdoor"}


def _pct(parte: float, total: float) -> float | None:
    return round(parte / total * 100, 1) if total else None


def _barras(itens: Iterable[tuple[str, int]]) -> list[dict[str, Any]]:
    """Linhas rótulo/valor com a largura relativa ao maior valor."""
    linhas = list(itens)
    maior = max((valor for _, valor in linhas), default=0)
    return [
        {"rotulo": rotulo, "valor": valor, "largura": round(valor / maior * 100) if maior else 0}
        for rotulo, valor in linhas
    ]


def _agrupa(nomes: Iterable[str]) -> Counter[str]:
    """Conta ignorando maiúsculas; mostra a grafia mais frequente."""
    grafias: dict[str, Counter[str]] = {}
    for nome in nomes:
        if limpo := " ".join(nome.split()):
            grafias.setdefault(limpo.casefold(), Counter())[limpo] += 1
    return Counter({g.most_common(1)[0][0]: g.total() for g in grafias.values()})


def _cidade(local: str) -> str:
    """Cidade da vaga: cada fonte escreve estado e país de um jeito."""
    cidade = local.split(",", 1)[0].strip()
    return "Remoto (Brasil)" if cidade.casefold() in {"remoto", "brazil", "brasil"} else cidade


def _mensagens_com(templates: Iterable[MessageTemplate]) -> Q:
    """Mensagens enviadas que começam pelo texto fixo do template.

    Considera também o texto editado no admin, se houver. Template que começa
    por variável não tem parte fixa e fica de fora (casaria com tudo).
    """
    templates = list(templates)
    editados = BotMessage.objects.filter(key__in=[t.key for t in templates]).values_list(
        "text", flat=True
    )
    query = Q(pk__in=[])
    for texto in [t.text for t in templates] + list(editados):
        if prefixo := texto.split("{", 1)[0].strip():
            query |= Q(message_content__startswith=prefixo)
    return query


def alunos_queryset(*, incluir_teste: bool) -> QuerySet[UserProfile]:
    """Pessoas que falaram com o bot como aluno.

    Fora: perfis criados pelo login web (``web_<id>``: admin e donos de empresa)
    e números vinculados a uma empresa que nunca se cadastraram como aluno.
    """
    alunos = UserProfile.objects.exclude(phone_number__startswith="web_").exclude(
        company__isnull=False, ra__isnull=True
    )
    if not incluir_teste:
        alunos = alunos.exclude(pk__in=alunos.filter(student_test_email_q()).values("pk"))
    return alunos


def _por_periodo(contagem: dict[date, int], inicio: date, fim: date) -> list[dict[str, Any]]:
    """Série sem buracos: por dia até 31 dias, por semana até 31 semanas, senão por mês."""
    dias = (fim - inicio).days + 1
    if dias <= MAX_BARRAS:
        chave, formato = (lambda d: d), "%d/%m"
    elif dias <= MAX_BARRAS * 7:
        chave, formato = (lambda d: d - timedelta(days=d.weekday())), "%d/%m"
    else:
        chave, formato = (lambda d: d.replace(day=1)), "%m/%Y"
    soma: Counter[date] = Counter()
    for n in range(dias):
        dia = inicio + timedelta(days=n)
        soma[chave(dia)] += contagem.get(dia, 0)
    return _barras((d.strftime(formato), v) for d, v in sorted(soma.items()))


def _granularidade(dias: int) -> str:
    if dias + 1 <= MAX_BARRAS:
        return "por dia"
    return "por semana" if dias + 1 <= MAX_BARRAS * 7 else "por mês"


def _funil(alunos: QuerySet[UserProfile], desde, consultas: QuerySet[InteractionLog]) -> list[dict]:
    """Quem começou no período e até onde chegou (cada etapa exige a anterior)."""
    etapa = alunos.filter(created_at__gte=desde)
    etapas = [("Falaram com o bot", etapa)]
    for rotulo, filtro in (
        ("Aceitaram a privacidade (LGPD)", Q(privacy_consent_at__isnull=False)),
        ("Confirmaram o cadastro de aluno", Q(email_verified=True)),
        ("Escolheram o curso", Q(course__isnull=False)),
        ("Consultaram vagas", Q(pk__in=consultas.values("user_id"))),
        ("Candidataram-se a uma vaga local", Q(pk__in=JobApplication.objects.values("user_id"))),
    ):
        etapa = etapa.filter(filtro)
        etapas.append((rotulo, etapa))
    linhas = [(rotulo, qs.count()) for rotulo, qs in etapas]
    total = linhas[0][1]
    return [
        {**barra, "pct": _pct(barra["valor"], total)}
        for barra in (
            {"rotulo": r, "valor": v, "largura": round(v / total * 100) if total else 0}
            for r, v in linhas
        )
    ]


def _vagas_online() -> list[dict[str, Any]]:
    """Vagas online distintas (por link) coletadas nos últimos 7 dias."""
    desde = timezone.localdate() - timedelta(days=DIAS_VAGAS_ONLINE - 1)
    vagas: dict[str, dict[str, Any]] = {}
    for vaga in (
        DailyJob.objects.filter(fetched_date__gte=desde, search_term__is_default=True)
        .order_by("fetched_date")
        .values(
            "job_url",
            "company",
            "location",
            "source",
            "fetched_date",
            "search_term__course_id",
            "search_term__scope",
        )
    ):
        item = vagas.setdefault(vaga["job_url"], {**vaga, "cursos": set()})
        item["cursos"].add(vaga["search_term__course_id"])
    return list(vagas.values())


def _por_curso(
    alunos: QuerySet[UserProfile],
    ativos: QuerySet[UserProfile],
    consultas: QuerySet[InteractionLog],
    vagas_online: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    cadastrados = dict(
        alunos.filter(email_verified=True)
        .values_list("course_id")
        .annotate(n=Count("id"))
        .order_by()
    )
    ativos_curso = dict(ativos.values_list("course_id").annotate(n=Count("id")).order_by())
    consultas_curso = dict(
        consultas.values_list("user__course_id").annotate(n=Count("id")).order_by()
    )
    online: Counter[int] = Counter(c for vaga in vagas_online for c in vaga["cursos"])
    linhas = []
    for curso in Course.objects.filter(is_active=True).select_related("area"):
        n_alunos = cadastrados.get(curso.id, 0)
        locais = Job.objects.publicadas().for_area(curso.area).count()
        vagas = online[curso.id] + locais
        linhas.append(
            {
                "curso": curso.name,
                "alunos": n_alunos,
                "ativos": ativos_curso.get(curso.id, 0),
                "consultas": consultas_curso.get(curso.id, 0),
                "online": online[curso.id],
                "locais": locais,
                "vagas_por_aluno": round(vagas / n_alunos, 1) if n_alunos else None,
            }
        )
    if cadastrados.get(None) or ativos_curso.get(None) or consultas_curso.get(None):
        linhas.append(
            {
                "curso": "Ainda sem curso definido",
                "alunos": cadastrados.get(None, 0),
                "ativos": ativos_curso.get(None, 0),
                "consultas": consultas_curso.get(None, 0),
                "online": None,
                "locais": None,
                "vagas_por_aluno": None,
            }
        )
    return sorted(linhas, key=lambda linha: -linha["alunos"])


def _qualidade(desde, alunos: QuerySet[UserProfile]) -> dict[str, Any]:
    acoes = BotActionLog.objects.filter(
        created_at__gte=desde, action_type="MENU", user__in=alunos.values("pk")
    )
    total = acoes.count()
    sucesso = acoes.filter(status="SUCCESS")
    media_ms = sucesso.aggregate(m=Avg("duration_ms"))["m"]
    checagens = BotHealthCheck.objects.filter(created_at__gte=desde)
    return {
        "respostas_ok_pct": _pct(sucesso.count(), total),
        "tempo_resposta_s": round(media_ms / 1000, 1) if media_ms is not None else None,
        "disponibilidade_pct": _pct(checagens.filter(status="online").count(), checagens.count()),
    }


def _empresas_e_vagas(desde, alunos: QuerySet[UserProfile]) -> dict[str, Any]:
    empresas = dict(Company.objects.values_list("status").annotate(n=Count("id")).order_by())
    vagas = dict(Job.objects.values_list("status").annotate(n=Count("id")).order_by())
    candidaturas = JobApplication.objects.filter(
        created_at__gte=desde, user__in=alunos.values("pk")
    )
    total = candidaturas.count()
    por_status = dict(candidaturas.values_list("status").annotate(n=Count("id")).order_by())
    return {
        "empresas_aprovadas": empresas.get(CompanyStatus.APPROVED, 0),
        "empresas_pendentes": empresas.get(CompanyStatus.PENDING, 0),
        "vagas_locais_publicadas": Job.objects.publicadas().count(),
        "vagas_locais_pendentes": vagas.get(JobStatus.PENDING, 0),
        "candidaturas": total,
        "candidaturas_status": _barras(
            (str(rotulo), por_status.get(valor, 0)) for valor, rotulo in ApplicationStatus.choices
        ),
        "candidaturas_vistas_pct": _pct(
            total - por_status.get(ApplicationStatus.PENDING, 0), total
        ),
    }


def get_indicadores_context(days: int = 30, incluir_teste: bool = True) -> dict[str, Any]:
    """Todos os indicadores da página, para os últimos ``days`` dias."""
    agora = timezone.now()
    hoje = timezone.localdate()
    inicio = hoje - timedelta(days=days - 1)
    desde = timezone.make_aware(timezone.datetime.combine(inicio, timezone.datetime.min.time()))

    alunos = alunos_queryset(incluir_teste=incluir_teste)
    mensagens = InteractionLog.objects.filter(user__in=alunos.values("pk"))
    recebidas = mensagens.filter(message_type="RECEIVED", created_at__gte=desde)
    enviadas = mensagens.filter(message_type="SENT")
    consulta_q = {nome: _mensagens_com(t) for nome, t in CONSULTAS.items()}
    todas_consultas = Q(pk__in=[])
    for query in consulta_q.values():
        todas_consultas |= query
    consultas_sempre = enviadas.filter(todas_consultas)
    consultas = consultas_sempre.filter(created_at__gte=desde)

    cadastrados = alunos.filter(email_verified=True)
    ativos = alunos.filter(pk__in=recebidas.values("user_id"))
    cadastrados_ativos = cadastrados.filter(pk__in=recebidas.values("user_id")).count()
    total_cadastrados = cadastrados.count()
    total_consultas = consultas.count()
    quem_consultou = consultas.values("user_id").distinct().count()

    vagas_online = _vagas_online()
    por_fonte = Counter(
        FONTES.get(v["source"], v["source"] or "Não informada") for v in vagas_online
    )
    por_empresa = _agrupa(v["company"] for v in vagas_online)
    por_local = _agrupa(_cidade(v["location"]) for v in vagas_online)
    por_dia_vaga = Counter(v["fetched_date"] for v in vagas_online)
    remotas = sum(v["search_term__scope"] == "remoto" for v in vagas_online)

    msgs_dia = dict(
        recebidas.annotate(dia=TruncDate("created_at"))
        .values_list("dia")
        .annotate(n=Count("id"))
        .order_by()
    )
    msgs_hora = dict(
        recebidas.annotate(hora=ExtractHour("created_at"))
        .values_list("hora")
        .annotate(n=Count("id"))
        .order_by()
    )
    total_msgs = recebidas.count()

    inscritos = cadastrados.filter(is_authenticated_utfpr=True, course__isnull=False)
    ultimo_resumo = alunos.aggregate(m=Max("weekly_review_sent_at"))["m"]

    contexto = {
        "period_days": days,
        "periodo_inicio": inicio,
        "gerado_em": agora,
        "incluir_teste": incluir_teste,
        "contas_teste": alunos_queryset(incluir_teste=True).filter(student_test_email_q()).count(),
        # Destaques
        "alunos_cadastrados": total_cadastrados,
        "alunos_novos": cadastrados.filter(created_at__gte=desde).count(),
        "alunos_ativos": cadastrados_ativos,
        "alunos_ativos_pct": _pct(cadastrados_ativos, total_cadastrados),
        "consultas": total_consultas,
        "consultas_por_aluno": round(total_consultas / quem_consultou, 1)
        if quem_consultou
        else None,
        "vagas_online": len(vagas_online),
        # Adesão
        "funil": _funil(alunos, desde, consultas_sempre),
        "uso_por_recurso": _barras(
            (nome, consultas.filter(query).count()) for nome, query in consulta_q.items()
        ),
        # Cursos
        "por_curso": _por_curso(alunos, ativos, consultas, vagas_online),
        # Mercado
        "vagas_fonte": _barras(por_fonte.most_common()),
        "vagas_empresa": _barras(por_empresa.most_common(TOP_N)),
        "vagas_local": _barras(por_local.most_common(TOP_N)),
        "vagas_dia": _por_periodo(por_dia_vaga, hoje - timedelta(days=DIAS_VAGAS_ONLINE - 1), hoje),
        "vagas_remotas": remotas,
        "vagas_regionais": len(vagas_online) - remotas,
        # Engajamento
        "mensagens": total_msgs,
        "mensagens_por_aluno": round(total_msgs / ativos.count(), 1) if total_msgs else None,
        "mensagens_periodo": _por_periodo(msgs_dia, inicio, hoje),
        "mensagens_hora": _barras((f"{h}h", msgs_hora.get(h, 0)) for h in range(24)),
        "granularidade": _granularidade(days - 1),
        "resumo_inscritos": inscritos.filter(weekly_review_opt_out=False).count(),
        "resumo_cancelados": inscritos.filter(weekly_review_opt_out=True).count(),
        "resumo_ultimo_envio": ultimo_resumo,
    }
    contexto.update(_empresas_e_vagas(desde, alunos))
    contexto.update(_qualidade(desde, alunos))
    return contexto


def linhas_csv(contexto: dict[str, Any]) -> list[list[Any]]:
    """Indicadores em linhas (seção, indicador, valor) para abrir em planilha."""

    def serie(secao: str, barras: list[dict[str, Any]]) -> list[list[Any]]:
        return [[secao, b["rotulo"], b["valor"]] for b in barras]

    linhas: list[list[Any]] = [["Seção", "Indicador", "Valor"]]
    linhas += [
        ["Período", "Início", contexto["periodo_inicio"].strftime("%d/%m/%Y")],
        ["Período", "Dias", contexto["period_days"]],
        ["Período", "Inclui contas de teste", "sim" if contexto["incluir_teste"] else "não"],
    ]
    for rotulo, chave in (
        ("Alunos cadastrados", "alunos_cadastrados"),
        ("Alunos novos no período", "alunos_novos"),
        ("Alunos ativos no período", "alunos_ativos"),
        ("Cadastrados que usaram no período (%)", "alunos_ativos_pct"),
        ("Consultas a vagas", "consultas"),
        ("Vagas online (7 dias)", "vagas_online"),
        ("Vagas online regionais (7 dias)", "vagas_regionais"),
        ("Vagas online remotas (7 dias)", "vagas_remotas"),
        ("Vagas locais publicadas", "vagas_locais_publicadas"),
        ("Empresas aprovadas", "empresas_aprovadas"),
        ("Empresas pendentes", "empresas_pendentes"),
        ("Candidaturas", "candidaturas"),
        ("Mensagens recebidas", "mensagens"),
        ("Inscritos no resumo semanal", "resumo_inscritos"),
        ("Cancelaram o resumo semanal", "resumo_cancelados"),
        ("Mensagens atendidas sem erro (%)", "respostas_ok_pct"),
        ("Tempo médio do bot para responder (s)", "tempo_resposta_s"),
        ("Disponibilidade do WhatsApp (%)", "disponibilidade_pct"),
    ):
        valor = contexto[chave]
        linhas.append(["Resumo", rotulo, "" if valor is None else valor])
    linhas += serie("Funil de adesão", contexto["funil"])
    linhas += serie("Uso por recurso", contexto["uso_por_recurso"])
    for curso in contexto["por_curso"]:
        for rotulo, chave in (
            ("alunos", "alunos"),
            ("ativos", "ativos"),
            ("consultas", "consultas"),
            ("vagas online", "online"),
            ("vagas locais", "locais"),
        ):
            valor = curso[chave]
            linhas.append(
                ["Por curso", f"{curso['curso']}: {rotulo}", "" if valor is None else valor]
            )
    linhas += serie("Vagas online por fonte", contexto["vagas_fonte"])
    linhas += serie("Vagas online por empresa", contexto["vagas_empresa"])
    linhas += serie("Vagas online por local", contexto["vagas_local"])
    linhas += serie("Candidaturas por situação", contexto["candidaturas_status"])
    linhas += serie(f"Mensagens {contexto['granularidade']}", contexto["mensagens_periodo"])
    linhas += serie("Mensagens por hora", contexto["mensagens_hora"])
    return [[_celula_segura(c) for c in linha] for linha in linhas]


def _celula_segura(valor: Any) -> Any:
    """Nome de empresa vem de fora: neutraliza fórmula ("=...") na planilha."""
    if isinstance(valor, str) and valor[:1] in {"=", "+", "-", "@", "\t", "\r"}:
        return f"'{valor}"
    return valor
