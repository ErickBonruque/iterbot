from django.db import models


class TimeStampedModel(models.Model):
    """
    Uma classe abstrata base que fornece campos auto-atualizados
    created_at e updated_at.
    """

    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Criado em")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="Atualizado em")

    class Meta:
        abstract = True
