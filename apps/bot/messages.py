"""Central registry for bot message templates."""

from dataclasses import dataclass


@dataclass(frozen=True)
class MessageTemplate:
    key: str
    text: str


@dataclass(frozen=True)
class AuthMessages:
    login_already_registered: MessageTemplate = MessageTemplate(
        "auth.login_already_registered",
        "✅ Você já está cadastrado! Selecione a opção 1 para buscar vagas.",
    )
    login_prompt_ra: MessageTemplate = MessageTemplate(
        "auth.login_prompt_ra",
        "🔐 *Cadastro UTFPR* (1 de 2)\n\nDigite só o seu *RA*: a letra *a* e 7 números.\n"
        "Exemplo: a1234567\n\n_(Digite 'cancelar' para voltar)_",
    )
    login_ra_invalid: MessageTemplate = MessageTemplate(
        "auth.login_ra_invalid",
        "❌ Isso não parece um RA.\n\nO RA é a letra *a* e 7 números. Exemplo: a1234567\n\n"
        "Digite só o seu RA ou 'cancelar' para voltar.",
    )
    login_ra_is_email: MessageTemplate = MessageTemplate(
        "auth.login_ra_is_email",
        "❌ Isso parece um e-mail. Agora eu preciso só do *RA* (o e-mail vem no próximo "
        "passo).\n\nExemplo de RA: a1234567\n\nDigite só o seu RA ou 'cancelar' para voltar.",
    )
    login_prompt_email: MessageTemplate = MessageTemplate(
        "auth.login_prompt_email",
        "🔐 *Verificação de E-mail* (2 de 2)\n\nAgora digite seu *e-mail institucional*, terminado em "
        "@alunos.utfpr.edu.br\n\n_(Digite 'cancelar' para voltar)_",
    )
    login_flow_error: MessageTemplate = MessageTemplate(
        "auth.login_flow_error",
        "❌ Erro de fluxo. Por favor, comece novamente.",
    )
    login_email_invalid: MessageTemplate = MessageTemplate(
        "auth.login_email_invalid",
        "❌ Esse e-mail não vale. Digite o endereço completo, terminado em @alunos.utfpr.edu.br.\n"
        "Exemplo: nome@alunos.utfpr.edu.br\n\nDigite 'cancelar' para voltar ao menu.",
    )
    login_waiting_confirmation: MessageTemplate = MessageTemplate(
        "auth.login_waiting_confirmation",
        "📧 *Confirmação de E-mail*\n\nEnviamos um link de confirmação para:\n`{email}`\n\nClique no link para confirmar seu e-mail.\nO link expira em 24 horas.\n\nApós confirmar, você terá acesso ao bot.\n\nNão recebeu? Digite 'reenviar'.\nE-mail errado? Digite o e-mail certo.",
    )
    login_resend_success: MessageTemplate = MessageTemplate(
        "auth.login_resend_success",
        "📧 E-mail de confirmação reenviado!\n\nVerifique sua caixa de entrada (e spam também).\n\nDigite 'menu' para voltar ao início.",
    )
    login_resend_error: MessageTemplate = MessageTemplate(
        "auth.login_resend_error",
        "❌ Erro ao reenviar. Tente novamente ou digite 'menu' para voltar.",
    )
    login_waiting_status: MessageTemplate = MessageTemplate(
        "auth.login_waiting_status",
        "⏳ Aguardando confirmação de e-mail...\n\nClique no link enviado para seu e-mail ou digite 'reenviar' para receber novamente.\n\nE-mail errado? Digite o e-mail certo.\n\nDigite 'menu' para voltar ao início.",
    )
    logout_success: MessageTemplate = MessageTemplate(
        "auth.logout_success",
        "🔒 Você saiu do sistema. Até logo!",
    )
    privacy_consent: MessageTemplate = MessageTemplate(
        "auth.privacy_consent",
        "🔒 *Antes de começar: privacidade*\n\n"
        "O IterBot é um projeto da UTFPR Santa Helena que indica vagas de estágio e emprego. "
        "Para isso, guardamos: seu número de WhatsApp, RA, e-mail @alunos, curso e, se você se "
        "candidatar a uma vaga, o mini-perfil que você informar.\n\n"
        "• Usamos esses dados só para indicar vagas e encaminhar suas candidaturas.\n"
        "• A empresa só recebe seus dados quando *você* se candidata a uma vaga dela.\n"
        "• Não pedimos senha.\n"
        "• Para ver, corrigir ou apagar seus dados: {contact_email}\n"
        "• Para não receber o resumo semanal de vagas, digite *parar*.\n\n"
        "Você concorda?\n1️⃣ Aceito\n2️⃣ Não aceito",
    )
    privacy_consent_accepted: MessageTemplate = MessageTemplate(
        "auth.privacy_consent_accepted",
        "✅ Obrigado! Seu aceite foi registrado.",
    )
    privacy_consent_declined: MessageTemplate = MessageTemplate(
        "auth.privacy_consent_declined",
        "Tudo bem! Apaguei esta conversa do IterBot e não vou guardar seus dados.\n\n"
        "Se mudar de ideia, é só mandar *oi*.",
    )
    login_welcome_back: MessageTemplate = MessageTemplate(
        "auth.login_welcome_back",
        "✅ *Bem-vindo de volta!*\n\nSeu e-mail `{email}` já foi verificado anteriormente, então você está autenticado direto.\n\nDigite *menu* para ver as opções disponíveis.",
    )
    login_email_in_use: MessageTemplate = MessageTemplate(
        "auth.login_email_in_use",
        "⚠️ Esse e-mail já está vinculado a outro número de WhatsApp.\n\n"
        "Digite outro e-mail @alunos.utfpr.edu.br ou 'cancelar' para voltar.",
    )
    login_test_account: MessageTemplate = MessageTemplate(
        "auth.login_test_account",
        "✅ *Conta de teste*\n\nVocê entrou com a conta de teste `{email}`: o cadastro foi "
        "aceito sem o link de confirmação (um aluno de verdade recebe o link no e-mail "
        "@alunos).\n\n"
        "Digite *menu* para ver as opções disponíveis.",
    )


@dataclass(frozen=True)
class MenuMessages:
    brand_header: str = (
        "🌟 *IterBot* | Assistente de Vagas da UTFPR\n"
        "Conecto você às oportunidades certas para o seu curso."
    )
    main_authenticated: MessageTemplate = MessageTemplate(
        "menu.main_authenticated",
        "{brand_header}\n\n👤 *Usuário*: {ra}\n\n📋 *Menu Principal*:\n1️⃣ Buscar Vagas\n2️⃣ Ver Review de Vagas\n3️⃣ Vagas do meu curso\n4️⃣ Sair da Conta\n5️⃣ Trocar Curso Preferido{switch_empresa}\n\nDigite o número da opção desejada.",
    )
    main_unauthenticated: MessageTemplate = MessageTemplate(
        "menu.main_unauthenticated",
        "{brand_header}\n\n📋 *Menu Principal*:\n1️⃣ Cadastro/Login de aluno\n2️⃣ Cadastro/Login de empresa\n\nDigite o número da opção desejada.",
    )
    company_onboarding_menu: MessageTemplate = MessageTemplate(
        "menu.company_onboarding_menu",
        "{brand_header}\n\n🏢 *Onboarding para Empresas*\n\n1️⃣ Criar conta no portal\n2️⃣ Já tenho conta — entrar\n\nDigite 1 ou 2 para continuar.",
    )
    company_onboarding_signup: MessageTemplate = MessageTemplate(
        "menu.company_onboarding_signup",
        "✅ *Cadastro de Empresa*\n\nCrie sua conta no portal:\n{signup_url}\n\nApós o cadastro, volte e use a opção *2 — Já tenho conta* para entrar pelo WhatsApp.\n\n💡 Ao entrar pelo WhatsApp, você receberá notificações sobre suas vagas e estudantes interessados.",
    )
    company_approved_notification: MessageTemplate = MessageTemplate(
        "menu.company_approved_notification",
        "✅ *Empresa aprovada!*\n\n"
        "Olá, *{company_name}*! Sua empresa foi aprovada no IterBot UTFPR.\n\n"
        "Agora você pode cadastrar vagas para os alunos da UTFPR.{portal_line}\n"
        "📱 Digite *menu* aqui no WhatsApp para acessar o painel da empresa e receber notificações.",
    )
    company_login_ask_email: MessageTemplate = MessageTemplate(
        "menu.company_login_ask_email",
        "📧 Digite o *e-mail* que você usou para cadastrar sua empresa no portal:",
    )
    company_login_not_found: MessageTemplate = MessageTemplate(
        "menu.company_login_not_found",
        "❌ Nenhuma empresa encontrada com esse e-mail.\n\nVerifique o e-mail e tente novamente, ou cadastre sua empresa com a opção *1 — Criar conta*.",
    )
    company_login_ask_password: MessageTemplate = MessageTemplate(
        "menu.company_login_ask_password",
        "🔑 Digite a *senha* do portal da empresa:\n\n_(Digite 'cancelar' para voltar)_",
    )
    company_login_wrong_credentials: MessageTemplate = MessageTemplate(
        "menu.company_login_wrong_credentials",
        "❌ E-mail ou senha incorretos.\n\nTente novamente ou digite *cancelar* para voltar.",
    )
    company_welcome: MessageTemplate = MessageTemplate(
        "menu.company_welcome",
        "🏢 *{company_name}* — bem-vinda ao IterBot!\n\nSua conta empresa está vinculada. Envie qualquer mensagem para acessar o menu.",
    )
    company_main: MessageTemplate = MessageTemplate(
        "menu.company_main",
        "{brand_header}\n\n🏢 *{company_name}*\n\n📋 *Menu Empresa*:\n1️⃣ Ver vagas cadastradas\n2️⃣ Acessar portal da empresa\n3️⃣ Cadastrar nova vaga (link)\n0️⃣ Sair da conta empresa{switch_aluno}\n\nDigite o número da opção desejada.",
    )
    company_jobs_header: MessageTemplate = MessageTemplate(
        "menu.company_jobs_header",
        "📋 *Vagas de {company_name}*:\n\n{jobs_list}\n\nTotal: {count} vaga(s).",
    )
    company_jobs_empty: MessageTemplate = MessageTemplate(
        "menu.company_jobs_empty",
        "📭 Nenhuma vaga cadastrada ainda.\n\nUse a opção *3 — Cadastrar nova vaga* para publicar sua primeira vaga.",
    )
    company_job_item: MessageTemplate = MessageTemplate(
        "menu.company_job_item",
        "• *{titulo}* ({tipo}) — _{status}_",
    )
    company_portal_link: MessageTemplate = MessageTemplate(
        "menu.company_portal_link",
        "🌐 *Portal da Empresa*\n\nAcesse o painel: {profile_url}",
    )
    company_new_job_link: MessageTemplate = MessageTemplate(
        "menu.company_new_job_link",
        "➕ *Cadastrar Nova Vaga*\n\nAcesse o formulário: {new_job_url}",
    )
    company_logout_success: MessageTemplate = MessageTemplate(
        "menu.company_logout_success",
        "👋 Você saiu da conta empresa.\n\nPara entrar novamente, envie *empresa* a qualquer momento.",
    )
    company_reauth_success: MessageTemplate = MessageTemplate(
        "menu.company_reauth_success",
        "✅ Bem-vinda de volta, *{company_name}*!",
    )
    unknown_command: MessageTemplate = MessageTemplate(
        "menu.unknown_command",
        "❓ Comando não reconhecido.\n\nDigite *menu* para ver as opções disponíveis.",
    )

    weekly_review_opt_out: MessageTemplate = MessageTemplate(
        "menu.weekly_review_opt_out",
        "🔕 Pronto, você não vai mais receber o resumo semanal de vagas.\n\n"
        "Para voltar a receber, digite *retomar*.",
    )
    feedback_link: MessageTemplate = MessageTemplate(
        "menu.feedback_link",
        "💬 *Sua opinião sobre o IterBot*\n\n"
        "Leva 2 minutos e ajuda muito a melhorar o bot:\n{feedback_url}\n\n"
        "Obrigado! Digite *menu* para voltar.",
    )
    feedback_unavailable: MessageTemplate = MessageTemplate(
        "menu.feedback_unavailable",
        "💬 O formulário de opinião ainda não está disponível. Digite *menu* para voltar.",
    )
    weekly_review_opt_in: MessageTemplate = MessageTemplate(
        "menu.weekly_review_opt_in",
        "🔔 Pronto, você voltará a receber o resumo semanal de vagas.",
    )


@dataclass(frozen=True)
class SearchMessages:
    auth_required: MessageTemplate = MessageTemplate(
        "search.auth_required",
        "🔒 Você precisa se cadastrar primeiro (Opção 1).",
    )
    no_courses: MessageTemplate = MessageTemplate(
        "search.no_courses",
        "⚠️ Nenhum curso cadastrado no sistema.",
    )
    selection_intro: MessageTemplate = MessageTemplate(
        "search.selection_intro",
        "🎓 *Selecione seu Curso*:\n\n{courses_menu}\n\nDigite o número correspondente:",
    )
    invalid_course_non_numeric: MessageTemplate = MessageTemplate(
        "search.invalid_course_non_numeric",
        "❌ Digite apenas o número do curso.",
    )
    invalid_course_number: MessageTemplate = MessageTemplate(
        "search.invalid_course_number",
        "❌ Número inválido. Tente novamente.",
    )
    missing_course: MessageTemplate = MessageTemplate(
        "search.missing_course",
        "❌ Curso não selecionado. Comece novamente pelo menu.",
    )
    no_terms_for_course: MessageTemplate = MessageTemplate(
        "search.no_terms_for_course",
        "⚠️ O curso {course_name} não tem termos de busca configurados.",
    )
    term_selection_intro: MessageTemplate = MessageTemplate(
        "search.term_selection_intro",
        "🔍 Curso: *{course_name}*\nQue vagas você quer ver?\n\n{terms_menu}\n\nDigite o número:",
    )
    invalid_term_non_numeric: MessageTemplate = MessageTemplate(
        "search.invalid_term_non_numeric",
        "❌ Digite apenas o número.",
    )
    invalid_term_number: MessageTemplate = MessageTemplate(
        "search.invalid_term_number",
        "❌ Número inválido.",
    )
    searching_jobs: MessageTemplate = MessageTemplate(
        "search.searching_jobs",
        "🔎 Buscando vagas para: *{term_name}*... Aguarde.",
    )
    search_timeout: MessageTemplate = MessageTemplate(
        "search.search_timeout",
        "⏰ A busca demorou demais e foi cancelada. Tente novamente mais tarde.\n\nDigite *menu* para voltar ao menu principal.",
    )
    search_error: MessageTemplate = MessageTemplate(
        "search.search_error",
        "⚠️ Ocorreu um erro ao buscar vagas. Tente novamente mais tarde.\n\nDigite *menu* para voltar ao menu principal.",
    )
    no_jobs: MessageTemplate = MessageTemplate(
        "search.no_jobs",
        "😔 Hoje não encontrei vagas da sua área — estágio na região ou remoto.\n\n"
        "_A busca roda todo dia às 7h; tente de novo amanhã._",
    )
    results_header: MessageTemplate = MessageTemplate(
        "search.results_header",
        "🚀 *{term_name}* — {course_name}",
    )
    course_preference_saved: MessageTemplate = MessageTemplate(
        "search.course_preference_saved",
        "✅ Curso *{course_name}* salvo como preferência. Na próxima busca vou pular esta etapa.",
    )
    course_preference_updated: MessageTemplate = MessageTemplate(
        "search.course_preference_updated",
        "✅ Preferência atualizada para *{course_name}*.",
    )


@dataclass(frozen=True)
class ReviewMessages:
    missing_course: MessageTemplate = MessageTemplate(
        "review.missing_course",
        "⚠️ Você não tem curso definido.\n\nUse a opção *1 - Buscar Vagas* para selecionar seu curso primeiro.",
    )
    searching_review: MessageTemplate = MessageTemplate(
        "review.searching_review",
        "🔎 Buscando vagas para você... Aguarde um momento.",
    )
    review_error: MessageTemplate = MessageTemplate(
        "review.review_error",
        "❌ Ocorreu um erro ao buscar vagas. Tente novamente mais tarde.",
    )
    no_jobs: MessageTemplate = MessageTemplate(
        "review.no_jobs",
        "😔 Não encontrei vagas para o seu curso no momento.\n\n_Tente novamente em alguns dias ou use a opção *1 - Buscar Vagas* para busca manual._",
    )
    weekly_header: MessageTemplate = MessageTemplate(
        "review.weekly_header",
        "🎓 *Review de Vagas — {course_name}*",
    )
    weekly_summary: MessageTemplate = MessageTemplate(
        "review.weekly_summary",
        "Encontrei *{count}* oportunidades para voce esta semana:",
    )
    weekly_footer: MessageTemplate = MessageTemplate(
        "review.weekly_footer",
        '_Para ver mais vagas, acesse o menu e escolha "Buscar Vagas"._',
    )
    weekly_local_header: MessageTemplate = MessageTemplate(
        "review.weekly_local_header",
        "📍 *Vagas locais — {course_name}*",
    )
    weekly_local_summary: MessageTemplate = MessageTemplate(
        "review.weekly_local_summary",
        "Encontrei *{count}* vaga(s) local(is) para a sua área esta semana:",
    )
    weekly_no_local_jobs: MessageTemplate = MessageTemplate(
        "review.weekly_no_local_jobs",
        "📭 *Vagas locais — {course_name}*\n\nEsta semana não há vagas locais novas para a sua área.\n\nUse a opção *1 - Buscar Vagas* no menu para ver oportunidades online.",
    )


@dataclass(frozen=True)
class LocalJobsMessages:
    no_course: MessageTemplate = MessageTemplate(
        "local_jobs.no_course",
        "🎓 Você ainda não escolheu um curso.\n\nUse a opção *1 - Buscar Vagas* ou *Trocar Curso Preferido* para definir seu curso e ver as vagas locais da sua área.",
    )
    list_intro: MessageTemplate = MessageTemplate(
        "local_jobs.list_intro",
        "📍 *Vagas locais para {course_name}*:\n\n{jobs_menu}\n\nDigite o *número* da vaga para ver os detalhes (ou *menu* para voltar).",
    )
    empty: MessageTemplate = MessageTemplate(
        "local_jobs.empty",
        "📭 No momento não há vagas locais para a área do curso *{course_name}*.\n\nVolte em breve ou use a opção *1 - Buscar Vagas* para ver oportunidades online.",
    )
    invalid_selection: MessageTemplate = MessageTemplate(
        "local_jobs.invalid_selection",
        "❌ Número inválido. Digite o número de uma vaga da lista (ou *menu* para voltar).",
    )
    job_unavailable: MessageTemplate = MessageTemplate(
        "local_jobs.job_unavailable",
        "⚠️ Essa vaga não está mais disponível.\n\nDigite *menu* para voltar ao início.",
    )
    detail: MessageTemplate = MessageTemplate(
        "local_jobs.detail",
        "💼 *{titulo}*\n🏢 {company}\n💰 {salario}\n🧩 {tipo}\n\n📝 *Descrição*\n{descricao}\n\n✅ *Requisitos*\n{requisitos}\n\n_Digite *candidatar* para se candidatar a esta vaga, ou *menu* para voltar._",
    )
    apply_coming_soon: MessageTemplate = MessageTemplate(
        "local_jobs.apply_coming_soon",
        "🚧 A candidatura pelo WhatsApp estará disponível em breve!\n\nPor enquanto, anote a vaga e entre em contato com a empresa. Digite *menu* para voltar ao início.",
    )


@dataclass(frozen=True)
class ApplicationMessages:
    already_applied: MessageTemplate = MessageTemplate(
        "application.already_applied",
        "✅ Você já se candidatou a esta vaga. Aguarde o contato da empresa.\n\nDigite *menu* para voltar.",
    )
    prompt_periodo: MessageTemplate = MessageTemplate(
        "application.prompt_periodo",
        "📝 *Mini-perfil* (1/3)\n\nEm que *período/semestre* você está? (ex.: 5º período)\n\n_(Digite 'cancelar' para desistir)_",
    )
    prompt_skills: MessageTemplate = MessageTemplate(
        "application.prompt_skills",
        "📝 *Mini-perfil* (2/3)\n\nQuais suas principais *habilidades/competências*? (ex.: Python, Django, SQL)",
    )
    prompt_link: MessageTemplate = MessageTemplate(
        "application.prompt_link",
        "📝 *Mini-perfil* (3/3)\n\nEnvie um *link* do seu LinkedIn ou currículo.\n\n_(Digite 'pular' se não tiver)_",
    )
    invalid_field: MessageTemplate = MessageTemplate(
        "application.invalid_field",
        "❌ Resposta inválida. Tente novamente ou digite 'cancelar'.",
    )
    invalid_link: MessageTemplate = MessageTemplate(
        "application.invalid_link",
        "❌ Link inválido. Envie uma URL válida (ex.: https://linkedin.com/in/voce) ou digite 'pular'.",
    )
    confirm: MessageTemplate = MessageTemplate(
        "application.confirm",
        "📋 *Confirme sua candidatura*\n\n💼 *Vaga*: {titulo}\n🏢 *Empresa*: {company}\n\n*Seu perfil*:\n🎓 Período: {periodo}\n🧩 Skills: {skills}\n🔗 Link: {link}\n\nDigite *confirmar* para enviar sua candidatura ou *cancelar* para desistir.",
    )
    success: MessageTemplate = MessageTemplate(
        "application.success",
        "🎉 *Candidatura enviada!*\n\nA empresa *{company}* recebeu seu interesse pela vaga *{titulo}* e seu mini-perfil.\n\nBoa sorte! Digite *menu* para voltar.",
    )
    error: MessageTemplate = MessageTemplate(
        "application.error",
        "❌ Não foi possível registrar sua candidatura agora. Tente novamente mais tarde.\n\nDigite *menu* para voltar.",
    )
    job_unavailable: MessageTemplate = MessageTemplate(
        "application.job_unavailable",
        "⚠️ Esta vaga não está mais disponível para candidatura.\n\nDigite *menu* para voltar.",
    )


@dataclass(frozen=True)
class SystemMessages:
    action_cancelled: MessageTemplate = MessageTemplate(
        "system.action_cancelled",
        "✅ Ação cancelada.",
    )
    portal_unavailable: MessageTemplate = MessageTemplate(
        "system.portal_unavailable",
        "⚠️ Portal de empresas temporariamente indisponivel. Tente novamente em alguns minutos.",
    )
    webhook_error: MessageTemplate = MessageTemplate(
        "system.webhook_error",
        "Erro",
    )
    processing_error: MessageTemplate = MessageTemplate(
        "system.processing_error",
        "⚠️ Tive um problema e não consegui processar sua mensagem.\n\n"
        "Digite *menu* para recomeçar.",
    )
    method_not_allowed: MessageTemplate = MessageTemplate(
        "system.method_not_allowed",
        "Método não permitido",
    )


@dataclass(frozen=True)
class TaskMessages:
    alert_subject_offline: MessageTemplate = MessageTemplate(
        "tasks.alert_subject_offline",
        "[IterBot] ⚠️ Bot WhatsApp offline",
    )
    alert_offline_intro: MessageTemplate = MessageTemplate(
        "tasks.alert_offline_intro",
        "O bot WhatsApp (sessão: {session_name}) foi detectado como OFFLINE.",
    )
    alert_status_line: MessageTemplate = MessageTemplate(
        "tasks.alert_status_line",
        "Status atual: {current_status}",
    )
    alert_error_line: MessageTemplate = MessageTemplate(
        "tasks.alert_error_line",
        "Mensagem de erro: {error_message}",
    )
    alert_reconnect_line: MessageTemplate = MessageTemplate(
        "tasks.alert_reconnect_line",
        "Tentativa de reconexão automática: {reconnect_result}",
    )
    confirm_email_subject: MessageTemplate = MessageTemplate(
        "tasks.confirm_email_subject",
        "[IterBot] Confirme seu e-mail institucional",
    )
    confirm_email_greeting: MessageTemplate = MessageTemplate(
        "tasks.confirm_email_greeting",
        "Olá, {ra}!",
    )


@dataclass(frozen=True)
class BotMessages:
    auth: AuthMessages = AuthMessages()
    menu: MenuMessages = MenuMessages()
    search: SearchMessages = SearchMessages()
    review: ReviewMessages = ReviewMessages()
    local_jobs: LocalJobsMessages = LocalJobsMessages()
    application: ApplicationMessages = ApplicationMessages()
    system: SystemMessages = SystemMessages()
    tasks: TaskMessages = TaskMessages()


BOT_MESSAGES = BotMessages()
