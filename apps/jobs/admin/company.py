import structlog
from django import forms
from django.contrib import admin, messages
from django.utils import timezone
from django.utils.html import format_html
from unfold.admin import ModelAdmin

from apps.companies.acesso import AcessoEmpresaError, conflito_de_email, enviar_acesso
from apps.jobs.models.company import Company, CompanyStatus

logger = structlog.get_logger(__name__)


class CompanyAdminForm(forms.ModelForm):
    class Meta:
        model = Company
        fields = "__all__"

    def clean_email(self):
        email = self.cleaned_data["email"]
        # Na empresa nova o e-mail vira o login do portal: barrar antes de salvar.
        if self.instance.pk is None:
            motivo = conflito_de_email(email)
            if motivo:
                raise forms.ValidationError(motivo)
        return email


@admin.register(Company)
class CompanyAdmin(ModelAdmin):
    form = CompanyAdminForm
    list_display = ("nome", "cnpj", "email", "telefone", "status_badge", "created_at")
    list_filter = ("status", "created_at")
    search_fields = ("nome", "cnpj", "email", "contato_nome")
    readonly_fields = ("acesso_portal", "created_at", "updated_at")
    ordering = ("-created_at",)
    actions = ["approve_companies", "block_companies", "send_portal_access"]
    change_form_show_cancel_button = True
    fieldsets = (
        (
            "Dados da Empresa",
            {"fields": ("nome", "cnpj", "email", "telefone", "endereco", "descricao")},
        ),
        ("Responsável", {"fields": ("contato_nome", "contato_cargo")}),
        ("Status", {"fields": ("status", "acesso_portal")}),
        ("Datas", {"fields": ("created_at", "updated_at"), "classes": ("collapse",)}),
    )
    add_fieldsets = (
        (
            "Dados da Empresa",
            {
                "fields": ("nome", "cnpj", "email", "telefone", "endereco", "descricao"),
                "description": (
                    "Ao salvar, a empresa recebe neste e-mail um link para criar a senha "
                    "do portal. O e-mail é o login dela."
                ),
            },
        ),
        ("Responsável", {"fields": ("contato_nome", "contato_cargo")}),
        ("Status", {"fields": ("status",)}),
    )

    def get_fieldsets(self, request, obj=None):
        return self.add_fieldsets if obj is None else super().get_fieldsets(request, obj)

    def get_changeform_initial_data(self, request):
        # Empresa cadastrada pela própria UTFPR já entra aprovada.
        return {"status": CompanyStatus.APPROVED, **super().get_changeform_initial_data(request)}

    @admin.display(description="Acesso ao portal")
    def acesso_portal(self, obj):
        if obj is None or obj.user_id is None:
            return 'Sem login. Use a ação "Enviar acesso ao portal" na lista de empresas.'
        if obj.user.has_usable_password():
            return f"Login {obj.user.email}, senha já criada pela empresa."
        return f"Login {obj.user.email}, aguardando a empresa criar a senha."

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        if not change:
            self._send_access(request, obj)

    def _send_access(self, request, company):
        try:
            acesso = enviar_acesso(company, request)
        except AcessoEmpresaError as exc:
            self.message_user(
                request, f"{company.nome}: acesso não enviado. {exc}", level=messages.ERROR
            )
            return
        if acesso.email_enviado:
            texto = "{}: e-mail com o link para criar a senha enviado para {}. "
            nivel = messages.SUCCESS
        else:
            texto = "{}: o e-mail para {} falhou. "
            nivel = messages.WARNING
        self.message_user(
            request,
            format_html(
                texto + "Se preferir, mande você mesmo este link (vale 3 dias): "
                '<a href="{}">{}</a>',
                company.nome,
                company.email,
                acesso.link,
                acesso.link,
            ),
            level=nivel,
        )

    @admin.action(
        description="Enviar acesso ao portal (link para criar a senha)", permissions=["change"]
    )
    def send_portal_access(self, request, queryset):
        for company in queryset:
            self._send_access(request, company)

    def status_badge(self, obj):
        colors = {
            CompanyStatus.PENDING: "#ffc107",
            CompanyStatus.APPROVED: "#28a745",
            CompanyStatus.BLOCKED: "#dc3545",
        }
        color = colors.get(obj.status, "#6c757d")
        return format_html(
            '<span style="background:{}; color:white; padding:4px 8px; border-radius:3px;">{}</span>',
            color,
            obj.get_status_display(),
        )

    status_badge.short_description = "Status"

    @admin.action(description="Aprovar empresas selecionadas", permissions=["change"])
    def approve_companies(self, request, queryset):
        pending = list(queryset.filter(status=CompanyStatus.PENDING).values_list("pk", flat=True))
        updated = queryset.filter(status=CompanyStatus.PENDING).update(
            status=CompanyStatus.APPROVED,
            updated_at=timezone.now(),
        )
        logger.info(
            "companies_approved_bulk",
            count=updated,
            admin_user=request.user.username,
        )
        if updated == 0:
            self.message_user(
                request,
                "Nenhuma empresa estava em estado elegível para aprovação.",
                level=messages.WARNING,
            )
        else:
            self.message_user(
                request,
                f"{updated} empresa(s) aprovada(s) com sucesso.",
                level=messages.SUCCESS,
            )
            try:
                from apps.bot.tasks import notify_company_approved_whatsapp

                for company_id in pending:
                    notify_company_approved_whatsapp.delay(company_id)
            except Exception as exc:
                logger.error("company_approval_notify_dispatch_failed", error=str(exc))

    @admin.action(description="Bloquear empresas selecionadas", permissions=["change"])
    def block_companies(self, request, queryset):
        updated = queryset.filter(
            status__in=[CompanyStatus.PENDING, CompanyStatus.APPROVED]
        ).update(status=CompanyStatus.BLOCKED, updated_at=timezone.now())
        logger.info(
            "companies_blocked_bulk",
            count=updated,
            admin_user=request.user.username,
        )
        if updated == 0:
            self.message_user(
                request,
                "Nenhuma empresa estava em estado elegível para bloqueio.",
                level=messages.WARNING,
            )
        else:
            self.message_user(
                request,
                f"{updated} empresa(s) bloqueada(s). As vagas delas saíram do bot e do resumo.",
                level=messages.WARNING,
            )

    def delete_model(self, request, obj):
        """Deleta a empresa e o auth.User vinculado (limpa allauth EmailAddress por cascade)."""
        user = obj.user
        obj.delete()
        if user is not None:
            user.delete()
            logger.info("company_user_deleted_with_company", admin_user=request.user.username)

    def delete_queryset(self, request, queryset):
        """Deleta em lote: remove auth.User de cada empresa antes de deletar."""
        user_ids = list(queryset.filter(user__isnull=False).values_list("user_id", flat=True))
        queryset.delete()
        if user_ids:
            from django.contrib.auth.models import User as AuthUser

            deleted, _ = AuthUser.objects.filter(pk__in=user_ids).delete()
            logger.info(
                "company_users_deleted_bulk",
                count=deleted,
                admin_user=request.user.username,
            )
