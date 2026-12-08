from django.contrib import admin, messages
from unfold.admin import ModelAdmin, TabularInline
from unfold.decorators import action
from unfold.enums import ActionVariant

from apps.jobs.models import JobSearchLog
from apps.jobs.services import select_relevant_jobs
from infra.jobspy.service import JobSearchService

from .models import Area, Course, SearchTerm

ACTION_KEY = "courses_searchterm_test_search"


class SearchTermInline(TabularInline):
    model = SearchTerm
    extra = 0
    fields = ("label", "term", "scope", "is_default", "priority")


@admin.register(Area)
class AreaAdmin(ModelAdmin):
    """Admin para grandes áreas de conhecimento."""

    list_display = ["name", "code", "icon", "is_active", "order"]
    list_editable = ["order"]
    list_filter = ["is_active"]
    search_fields = ["name", "code", "description"]
    readonly_fields = ["created_at", "updated_at"]
    ordering = ["order", "name"]

    fieldsets = (
        (None, {"fields": ("name", "code", "icon", "description", "is_active", "order")}),
        ("Datas", {"fields": ("created_at", "updated_at"), "classes": ("collapse",)}),
    )


@admin.register(Course)
class CourseAdmin(ModelAdmin):
    """Admin para cursos da UTFPR."""

    list_display = ["name", "code", "area", "level", "modality", "is_active", "order"]
    list_filter = ["is_active", "area", "level", "modality", "created_at"]
    search_fields = ["name", "code", "description"]
    readonly_fields = ["created_at", "updated_at"]
    autocomplete_fields = ["area"]
    ordering = ["order"]
    inlines = [SearchTermInline]

    fieldsets = (
        (None, {"fields": ("name", "code", "area", "description", "is_active", "order")}),
        (
            "Filtro de vagas online",
            {
                "fields": ("job_title_keywords", "job_course_names"),
                "description": (
                    "Usado pelos termos de busca com filtro de relevância: só chega ao "
                    "aluno a vaga da área do curso."
                ),
            },
        ),
        ("Detalhes", {"fields": ("level", "modality", "duration"), "classes": ("wide",)}),
        ("Datas", {"fields": ("created_at", "updated_at"), "classes": ("collapse",)}),
    )


@admin.register(SearchTerm)
class SearchTermAdmin(ModelAdmin):
    """Admin para termos de busca associados aos cursos."""

    change_form_template = "admin/courses/searchterm/change_form.html"
    actions_submit_line = ["test_search"]

    list_display = ["term", "label", "course", "scope", "is_default", "priority"]
    list_filter = ["is_default", "scope", "course", "created_at"]
    search_fields = ["term", "label", "course__name"]
    readonly_fields = ["created_at", "updated_at"]
    ordering = ["priority"]

    fieldsets = (
        (
            "Identificação",
            {
                "fields": ("course", "term", "label", "scope", "is_default", "priority"),
                "description": (
                    "O termo é o que o IterBot pesquisa nos sites de vagas todo dia; o nome "
                    "é como a opção aparece para o aluno. Para tirar um termo do ar sem "
                    "apagar, desligue Ativo. Depois de salvar, Testar busca mostra o que o "
                    "aluno veria."
                ),
            },
        ),
        # Ajuste fino da busca: os valores padrão servem para a maioria dos termos.
        (
            "Avançado: sites e local",
            {
                "fields": (
                    "site_name",
                    "location",
                    "distance",
                    "job_type",
                    "is_remote",
                    "country_indeed",
                ),
                "classes": ("collapse",),
            },
        ),
        (
            "Avançado: quantidade e período",
            {
                "fields": ("results_wanted", "hours_old", "offset"),
                "classes": ("collapse",),
            },
        ),
        (
            "Avançado: LinkedIn",
            {
                "fields": ("linkedin_fetch_description", "linkedin_company_ids"),
                "classes": ("collapse",),
            },
        ),
        ("Datas", {"fields": ("created_at", "updated_at"), "classes": ("collapse",)}),
    )

    @action(
        description="Testar busca",
        permissions=["change"],
        variant=ActionVariant.INFO,
    )
    def test_search(self, request, obj):
        service = JobSearchService()
        try:
            found = service.search(terms=[obj.term], **obj.to_search_kwargs())
            # Mostra o que o aluno vai ver: o resultado depois do filtro de
            # relevância do curso, com o motivo de cada recusa.
            results, reasons = select_relevant_jobs(obj, found)
            JobSearchLog.objects.create(
                user=None,
                search_term=obj.term,
                location=getattr(obj, "location", None),
                job_type=getattr(obj, "job_type", None),
                results_count=len(results),
                filters=obj.to_search_kwargs(),
                results_preview=results[:5],
            )
            request.session["job_search_results"] = results
            if not found:
                messages.warning(
                    request, "Nenhuma vaga encontrada com os parâmetros de busca atuais."
                )
            elif obj.scope:
                refused = ", ".join(
                    f"{reason}: {n}" for reason, n in reasons.most_common() if reason != "ok"
                )
                messages.warning(
                    request,
                    f"{len(results)} de {len(found)} vagas passaram no filtro de relevância"
                    + (f" (recusadas — {refused})" if refused else "")
                    + ". A lista abaixo é o que o aluno vê.",
                )
        except Exception as exc:
            request.session["job_search_results"] = []
            messages.warning(request, f"Erro ao executar busca: {exc}")

    def get_changeform_initial_data(self, request):
        # Termo novo pelo admin quase sempre é de estágio na região, com o filtro do curso.
        return {"scope": SearchTerm.SCOPE_REGIONAL, **super().get_changeform_initial_data(request)}

    def changeform_view(self, request, object_id, form_url="", extra_context=None):
        extra_context = extra_context or {}
        if "test_search" in request.GET:
            results = request.session.pop("job_search_results", None)
            if results is not None:
                extra_context["job_results"] = results
        return super().changeform_view(request, object_id, form_url, extra_context)

    def response_change(self, request, obj):
        if ACTION_KEY in request.POST:
            from django.http import HttpResponseRedirect
            from django.urls import reverse

            opts = self.model._meta
            url = reverse(f"admin:{opts.app_label}_{opts.model_name}_change", args=[obj.pk])
            return HttpResponseRedirect(url + "?test_search=1")
        return super().response_change(request, obj)
