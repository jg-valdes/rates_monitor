# rates_monitor

App personal (un solo dueño, SQLite) que responde dos preguntas: cuándo conviene pasar
UYU a BRL, y cuánto hay que pagar este mes por la vivienda según el CUB-SC.
Django + HTMX + Tailwind por CDN. La interfaz y los mensajes van en español; el código,
en inglés.

## Comandos

```bash
uv sync --all-groups
uv run manage.py runserver
uv run manage.py fetch_rates --days 3 --no-alerts   # refresca cotizaciones
uv run manage.py monthly_notice --dry-run           # muestra el aviso mensual sin enviarlo
```

Antes de dar un cambio por terminado (CI ejecuta lo mismo):

```bash
uv run ruff check . && uv run ruff format --check .
uv run manage.py makemigrations --check --dry-run
uv run pytest --cov-fail-under=95
```

## Reglas que no se deducen del código

- **El CUB nunca se guarda solo.** Los valores leídos de internet son propuestas hasta que
  el dueño los confirma en Vivienda, porque fijan importes contractuales. Un proceso
  automático puede usarlos para estimar, y debe decir que están sin confirmar.
- **Los pagos no se borran, se anulan** (`voided_at`). Una obligación con pagos o cerrada
  conserva su importe, su fecha y su CUB aunque cambie el plan.
- **Dinero en `Decimal`**, redondeado a centavos con `adjusted_amount`. Las cotizaciones son
  `float` con 6 decimales: UYU-USD ronda 0,0234 y con 4 se pierde precisión.
- **Un solo worker de Gunicorn.** El scheduler vive dentro de ese proceso; con dos workers
  los avisos salen duplicados.
- **Los horarios del scheduler son UTC**; las fechas de la app, America/Sao_Paulo.
- **Open Exchange Rates tiene cuota mensual.** Sus llamadas pasan por `oer_quota`.
- **Los errores de `requests` incluyen la URL**, y las de Telegram y OER llevan el token.
  Ocúltalo antes de registrar o mostrar el error, como hacen `send_telegram` y
  `network_error`.
- Las señales (`STRONG BUY`, ...) son constantes en inglés; se traducen al mostrarlas con
  `rates/translations.py`.

## Dónde está cada cosa

- `rates/services/`: cálculos e integraciones. Las vistas solo coordinan.
- `rates/scheduler.py` define cuándo corre cada tarea; `rates/cron.py`, qué hace.
- `rates/services/monthly_notice.py`: aviso mensual de Telegram.
- `rates/services/cub_fetcher.py`: lectura del CUB (planilla con OCR, tarjeta mensual e
  histórico). Es lo que más se rompe, porque depende de páginas ajenas.
- `docs/programming-guide.md` explica los patrones; `docs/deployment.md`, el servidor.

## Cuidado con

- Enviar a Telegram le llega al dueño de verdad. Para probar, usa `--dry-run`.
- `.env` y `db.sqlite3` tienen secretos y datos reales: no los muestres ni los modifiques.
  Para probar con datos, copia la base a otra carpeta y apunta `DATA_DIR` a ella.
- Los tests no salen a la red: simula `requests` en el módulo que lo usa.
