"""Cria (ou atualiza) uma conta do admin para a equipe da UTFPR, num perfil de permissões.

Uso no host:
    docker compose exec backend python manage.py criar_conta_equipe <usuario>
    docker compose exec backend python manage.py criar_conta_equipe <usuario> --perfil prae
    docker compose exec backend python manage.py criar_conta_equipe <usuario> --nova-senha

Perfis (cada um é um grupo do Django; a conta fica só nele):

- ``leitura`` (grupo "Somente leitura"): vê o painel, não altera nada.
- ``prae`` (grupo "PRAE"): o que a leitura vê e mais cadastrar, editar e apagar
  empresas, vagas, cursos, áreas e termos de busca; tirar candidatura e vaga
  online do ar.

Nenhum perfil vê o histórico de conversas com o bot (LGPD) nem os usuários do
Django, e nenhum é superusuário: QR e sessão do WhatsApp ficam com a equipe
técnica. A senha é gerada aqui e mostrada uma única vez. Rodar de novo
ressincroniza as permissões do grupo (útil depois de criar modelos novos).
"""

import secrets

from django.contrib.auth.models import Group, Permission, User
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.users.models import UserProfile

APPS = ("users", "courses", "jobs", "bot", "companies", "core")
# Conteúdo das mensagens trocadas com o bot fica só para quem opera o sistema.
MODELOS_FORA = {("bot", "interactionlog"), ("bot", "conversationstate")}

# (app, modelo) -> ações além de ver que o PRAE tem.
GESTAO_PRAE = {
    ("jobs", "company"): ("add", "change", "delete"),
    ("jobs", "job"): ("add", "change", "delete"),
    ("jobs", "jobapplication"): ("delete",),
    ("jobs", "dailyjob"): ("delete",),
    ("courses", "area"): ("add", "change", "delete"),
    ("courses", "course"): ("add", "change", "delete"),
    ("courses", "searchterm"): ("add", "change", "delete"),
}


def permissoes_de_leitura():
    perms = Permission.objects.select_related("content_type").filter(
        content_type__app_label__in=APPS, codename__startswith="view_"
    )
    return [
        p for p in perms if (p.content_type.app_label, p.content_type.model) not in MODELOS_FORA
    ]


def permissoes_prae():
    gestao = [
        Permission.objects.get(content_type__app_label=app, codename=f"{acao}_{modelo}")
        for (app, modelo), acoes in GESTAO_PRAE.items()
        for acao in acoes
    ]
    return permissoes_de_leitura() + gestao


PERFIS = {
    "leitura": ("Somente leitura", permissoes_de_leitura),
    "prae": ("PRAE", permissoes_prae),
}


class Command(BaseCommand):
    help = "Cria/atualiza uma conta do admin num perfil (senha gerada e exibida uma vez)."

    def add_arguments(self, parser):
        parser.add_argument("usuario")
        parser.add_argument("--perfil", choices=sorted(PERFIS), default="leitura")
        parser.add_argument("--email", default="")
        parser.add_argument(
            "--nova-senha",
            action="store_true",
            help="Gera outra senha para uma conta que já existe.",
        )

    @transaction.atomic
    def handle(self, *args, usuario, perfil, email, nova_senha, **options):
        nome_grupo, permissoes = PERFIS[perfil]
        grupo, _ = Group.objects.get_or_create(name=nome_grupo)
        grupo.permissions.set(permissoes())

        user = User.objects.filter(username=usuario).first()
        if user is not None and user.is_superuser:
            raise CommandError(f"'{usuario}' é superusuário: escolha outro nome para a conta.")

        criada = user is None
        if criada:
            # E-mail interno por padrão: o signal de User copia o e-mail para um
            # UserProfile, onde ele é único; em branco colidiria com outro vazio.
            user = User(username=usuario, email=email or f"{usuario}@iterbot.local")
        elif email:
            user.email = email
        user.is_staff = True
        user.is_superuser = False
        user.is_active = True

        senha = None
        if criada or nova_senha:
            senha = secrets.token_urlsafe(12)
            user.set_password(senha)
        user.save()
        # O signal cria um perfil "web_N" para todo User; conta da equipe não é
        # aluno e não pode inflar o total de alunos do painel.
        UserProfile.objects.filter(user=user).delete()

        # Só o grupo dá permissão: nada de permissão avulsa ou outro grupo.
        user.user_permissions.clear()
        user.groups.set([grupo])

        acao = "criada" if criada else "atualizada"
        self.stdout.write(self.style.SUCCESS(f"Conta '{usuario}' ({nome_grupo}) {acao}."))
        if senha:
            self.stdout.write(f"Senha (anote agora, não será mostrada de novo): {senha}")
        else:
            self.stdout.write("Senha mantida (use --nova-senha para gerar outra).")
