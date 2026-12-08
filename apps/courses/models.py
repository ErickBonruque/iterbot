from django.db import models

from apps.core.models import TimeStampedModel


class Area(TimeStampedModel):
    """
    Representa uma grande área de conhecimento (ex.: Tecnologia da Informação,
    Engenharias, Gestão/Negócios, Saúde). Cada curso pertence a uma área e cada
    vaga é ofertada para uma ou mais áreas (vazio = todas as áreas).
    """

    name = models.CharField(
        max_length=100,
        unique=True,
        verbose_name="Nome da área",
        help_text="Nome da grande área (ex.: Tecnologia da Informação)",
    )
    code = models.SlugField(
        max_length=30,
        blank=True,
        null=True,
        verbose_name="Código",
        help_text="Identificador curto opcional (ex.: ti, eng)",
    )
    description = models.TextField(
        blank=True,
        verbose_name="Descrição",
        help_text="Descrição da área",
    )
    icon = models.CharField(
        max_length=10,
        blank=True,
        verbose_name="Ícone",
        help_text="Emoji usado no menu do bot (opcional)",
    )
    is_active = models.BooleanField(
        default=True,
        verbose_name="Ativa",
        help_text="Área ativa no sistema",
    )
    order = models.IntegerField(
        default=0,
        verbose_name="Ordem",
        help_text="Ordem de exibição",
    )

    class Meta:
        ordering = ["order", "name"]
        verbose_name = "Área"
        verbose_name_plural = "Áreas"

    def __str__(self):
        return self.name


class Course(TimeStampedModel):
    """
    Representa um curso da UTFPR ou área de interesse.
    """

    name = models.CharField(max_length=100, help_text="Nome do curso", verbose_name="Nome")
    code = models.CharField(
        max_length=20,
        blank=True,
        null=True,
        help_text="Código do curso (ex: COENS)",
        verbose_name="Código",
    )
    description = models.TextField(
        blank=True, null=True, help_text="Descrição detalhada do curso", verbose_name="Descrição"
    )
    is_active = models.BooleanField(
        default=True, help_text="Curso ativo no sistema", verbose_name="Ativo"
    )
    order = models.IntegerField(default=0, help_text="Ordem de exibição", verbose_name="Ordem")
    level = models.CharField(
        max_length=50,
        blank=True,
        null=True,
        help_text="Nível do curso (ex: Graduação, Pós-graduação)",
        verbose_name="Nível",
    )
    modality = models.CharField(
        max_length=50,
        blank=True,
        null=True,
        help_text="Modalidade do curso (ex: Presencial, EAD)",
        verbose_name="Modalidade",
    )
    duration = models.IntegerField(
        blank=True, null=True, help_text="Duração do curso em semestres", verbose_name="Duração"
    )
    area = models.ForeignKey(
        Area,
        null=True,
        blank=True,
        related_name="courses",
        on_delete=models.SET_NULL,
        verbose_name="Área",
        help_text="Grande área de conhecimento do curso",
    )
    job_title_keywords = models.TextField(
        blank=True,
        default="",
        verbose_name="Palavras-chave da área (título da vaga)",
        help_text=(
            "Uma por linha ou separadas por vírgula, sem se preocupar com acento. "
            "Uma vaga online só chega ao aluno deste curso se o título tiver uma "
            "delas (ex.: desenvolvedor, programação, dados). Casa no início da "
            "palavra: 'desenvolv' pega 'desenvolvedora'. Vazio = não filtra por área."
        ),
    )
    job_course_names = models.TextField(
        blank=True,
        default="",
        verbose_name="Nomes do curso na descrição da vaga",
        help_text=(
            "Se a descrição da vaga citar um destes nomes (ex.: 'cursando Ciência "
            "da Computação'), a vaga também conta como da área, mesmo com título genérico."
        ),
    )

    class Meta:
        ordering = ["order", "name"]
        verbose_name = "Curso"
        verbose_name_plural = "Cursos"

    def __str__(self):
        return self.name


class SearchTerm(TimeStampedModel):
    """
    Termos de busca associados a um curso para usar no JobSpy.
    Ex: Curso 'Engenharia de Software' -> Termos 'Python', 'Django', 'Estágio TI'.
    """

    JOB_TYPE_CHOICES = [
        ("fulltime", "Tempo Integral"),
        ("parttime", "Meio Período"),
        ("internship", "Estágio"),
        ("contract", "Contrato"),
        ("temporary", "Temporário"),
        ("other", "Outro"),
    ]
    SCOPE_NONE = ""
    SCOPE_REGIONAL = "regional"
    SCOPE_REMOTE = "remoto"
    SCOPE_CHOICES = [
        (SCOPE_NONE, "Sem filtro (mostra tudo o que a busca trouxer)"),
        (SCOPE_REGIONAL, "Regional: estágio presencial no Oeste do Paraná, da área do curso"),
        (SCOPE_REMOTE, "Remoto: estágio ou vaga inicial remota, da área do curso"),
    ]
    COUNTRY_CHOICES = [
        ("Brazil", "Brasil"),
        ("USA", "Estados Unidos"),
        ("Argentina", "Argentina"),
        ("Canada", "Canadá"),
        ("Portugal", "Portugal"),
        ("UK", "Reino Unido"),
        ("Australia", "Austrália"),
        ("Germany", "Alemanha"),
        ("France", "França"),
        ("Spain", "Espanha"),
        ("Mexico", "México"),
        ("Chile", "Chile"),
    ]

    course = models.ForeignKey(
        Course, related_name="search_terms", on_delete=models.CASCADE, verbose_name="Curso"
    )
    term = models.CharField(
        max_length=100, help_text="Termo de busca para vagas", verbose_name="Termo de busca"
    )
    label = models.CharField(
        max_length=60,
        blank=True,
        default="",
        verbose_name="Nome no menu do bot",
        help_text="Como a opção aparece para o aluno no WhatsApp. Vazio = mostra o próprio termo.",
    )
    scope = models.CharField(
        max_length=10,
        blank=True,
        default=SCOPE_NONE,
        choices=SCOPE_CHOICES,
        verbose_name="Filtro de relevância",
        help_text=(
            "Aplicado depois da busca, com as palavras-chave do curso. Tira vaga de "
            "fora do Brasil, 'Jovem Aprendiz', sênior e vaga de outra área."
        ),
    )
    is_default = models.BooleanField(
        default=True, help_text="Termo padrão/ativo", verbose_name="Ativo"
    )
    priority = models.IntegerField(
        default=0,
        help_text="Prioridade na busca (maior = mais importante)",
        verbose_name="Prioridade",
    )

    # Padrões de um termo novo = termo regional de apps/courses/catalog.py
    # (_regional): quem cadastra pelo admin quase sempre quer vaga na região.
    site_name = models.CharField(
        max_length=100,
        default="linkedin,indeed,adzuna",
        help_text=(
            "Sites de busca separados por vírgula: linkedin, indeed, glassdoor, adzuna. "
            "LinkedIn ignora cidade e 'apenas remotas'; Indeed e Adzuna respeitam a "
            "cidade (a Adzuna não tem filtro de remoto: usa a palavra 'remoto')."
        ),
        verbose_name="Sites",
    )
    location = models.CharField(
        max_length=100,
        default="Santa Helena, Paraná, Brazil",
        help_text="Localização geográfica da busca",
        verbose_name="Local",
    )
    distance = models.IntegerField(
        blank=True,
        null=True,
        default=75,
        help_text="Distância em milhas do local de busca (padrão jobspy: 50)",
        verbose_name="Distância (milhas)",
    )
    job_type = models.CharField(
        max_length=20,
        blank=True,
        null=True,
        choices=JOB_TYPE_CHOICES,
        help_text="Tipo de vaga",
        verbose_name="Tipo de vaga",
    )
    is_remote = models.BooleanField(
        default=False,
        help_text="Filtrar apenas vagas remotas",
        verbose_name="Só remotas",
    )
    results_wanted = models.IntegerField(
        default=50,
        help_text="Número máximo de vagas por termo de busca",
        verbose_name="Máximo de vagas",
    )
    hours_old = models.IntegerField(
        default=336,
        help_text="Considerar vagas publicadas nas últimas N horas",
        verbose_name="Idade máxima (horas)",
    )
    country_indeed = models.CharField(
        max_length=50,
        default="Brazil",
        choices=COUNTRY_CHOICES,
        help_text="País para busca no Indeed e Glassdoor",
        verbose_name="País (Indeed)",
    )
    linkedin_fetch_description = models.BooleanField(
        default=False,
        help_text="Buscar descrição completa no LinkedIn (aumenta o tempo de busca)",
        verbose_name="Buscar descrição completa (LinkedIn)",
    )
    linkedin_company_ids = models.CharField(
        max_length=255,
        blank=True,
        null=True,
        help_text="IDs de empresas no LinkedIn separados por vírgula (ex: 123456,789012)",
        verbose_name="Empresas no LinkedIn (IDs)",
    )
    offset = models.IntegerField(
        default=0,
        help_text="Offset para paginação dos resultados de busca",
        verbose_name="Pular os primeiros",
    )

    class Meta:
        ordering = ["-priority", "term"]
        verbose_name = "Termo de Busca"
        verbose_name_plural = "Termos de Busca"
        unique_together = [["course", "term"]]

    def __str__(self):
        return f"{self.term} ({self.course.name})"

    @property
    def display_name(self) -> str:
        """Nome mostrado ao aluno no menu do bot."""
        return self.label or self.term

    def to_search_kwargs(self, limit_override: int | None = None) -> dict:
        """Retorna kwargs completos para `JobSearchService.search()` derivados
        deste SearchTerm.

        Uso central para garantir que admin e bot apliquem exatamente a mesma
        configuração (location, hours_old, is_remote, job_type, country_indeed,
        site_name, linkedin_*) — antes o bot ignorava tudo e usava defaults
        hardcoded, divergindo da busca executada no "Testar busca" do admin.

        Args:
            limit_override: Se informado, sobrescreve `results_wanted` (o bot
                limita em 5 por UX do WhatsApp).
        """
        site_list = [s.strip() for s in (self.site_name or "").split(",") if s.strip()]

        company_ids: list[int] | None = None
        if self.linkedin_company_ids:
            try:
                company_ids = [
                    int(i.strip()) for i in self.linkedin_company_ids.split(",") if i.strip()
                ]
            except ValueError:
                company_ids = None

        return {
            "location": self.location,
            "limit": limit_override if limit_override is not None else self.results_wanted,
            "hours_old": self.hours_old,
            "site_name": site_list or None,
            "distance": self.distance,
            "job_type": self.job_type or None,
            "is_remote": self.is_remote,
            "country_indeed": self.country_indeed,
            "linkedin_fetch_description": self.linkedin_fetch_description,
            "linkedin_company_ids": company_ids,
            "offset": self.offset,
        }
