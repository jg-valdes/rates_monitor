---
name: aviso-mensual
description: Revisa, prueba o cambia el aviso mensual de Telegram con las cotizaciones y la cuota de la vivienda. Úsala cuando el aviso no llegó, llegó con un importe raro, o se quiere cambiar su texto, sus días o su hora.
---

El aviso sale los días 1, 2 y 3 a las 13:00 UTC (10:00 en São Paulo). La tarea está en
`rates/scheduler.py`, los pasos en `rates/cron.py` y el mensaje en
`rates/services/monthly_notice.py`.

## Ver el mensaje

`uv run manage.py monthly_notice --dry-run` lo imprime con las cotizaciones guardadas.
Sin `--dry-run` refresca y envía de verdad: hazlo solo si el usuario lo pide. En el
servidor, el mismo comando va con `docker compose exec web` delante.

## No llegó

Busca la causa en `docker compose logs web`, en este orden:

1. No aparece `cron: monthly_notice start`: la tarea no corrió. El contenedor estaba caído
   a esa hora o `RUN_SCHEDULER` no está activo. Los días 2 y 3 vuelven a intentarlo.
2. `Telegram is not configured`: falta `TELEGRAM_BOT_TOKEN` o `TELEGRAM_CHAT_ID`.
3. Un error 400 o 403 de Telegram: el chat es incorrecto, el bot fue bloqueado, o el texto
   tiene Markdown sin escapar (`_escape`).

## El importe parece mal

La línea 📐 dice con qué CUB se calculó:

- "sin confirmar": se leyó de internet. Compáralo con la fuente antes de confirmarlo.
- "aún no está disponible": usa el último CUB guardado. Si la fuente ya publicó el mes,
  sigue con la skill `fuente-cub`.
- Un valor sin aclaración ya está confirmado; revisa el importe base y el CUB base del plan.

La fecha junto a cada cotización indica si está vieja. En fin de semana y feriados es normal
que sea la del último día hábil.
