"""
Validación de URLs de webhook.

Solo se aceptan los dominios oficiales de Discord y Slack para evitar SSRF:
sin esta comprobación, cualquier usuario podría hacer que el backend enviase
peticiones POST a direcciones internas (p. ej. http://db:5432 o 169.254.169.254).
"""

PREFIJOS_DISCORD = (
    "https://discord.com/api/webhooks/",
    "https://discordapp.com/api/webhooks/",
)
PREFIJOS_SLACK = ("https://hooks.slack.com/",)


def es_webhook_discord_valido(url: str | None) -> bool:
    return bool(url) and url.strip().startswith(PREFIJOS_DISCORD)


def es_webhook_slack_valido(url: str | None) -> bool:
    return bool(url) and url.strip().startswith(PREFIJOS_SLACK)
