---
name: fuente-cub
description: Diagnostica y arregla la lectura automática del CUB-SC cuando falla, no encuentra el mes o trae un valor dudoso. Úsala ante errores de "fuente CUB", "planilla CUB", tesseract u OCR, o si Sinduscon cambió su página.
---

`rates/services/cub_fetcher.py` lee tres fuentes, configuradas en `config/settings.py`:

| Variable | Qué es | Función |
|---|---|---|
| `CUB_SHEET_URL` | Planilla de Google con la tabla como imagen | `fetch_cub_sheet` (tesseract) |
| `CUB_CURRENT_SOURCE_URL` | Tarjeta "Residencial Médio" del mes | `parse_current_cub` |
| `CUB_SOURCE_URL` | Meses anteriores | `parse_cub_history` |

Para el mes vigente manda la planilla; la tarjeta es el respaldo.

## Pasos

1. Ejecuta por separado la función de cada fuente para saber cuál falla. tesseract viene en
   la imagen de Docker, pero puede faltar en local: eso no es un fallo de la fuente.
2. Guarda la respuesta real en una carpeta temporal y compárala con lo que espera el parser.
3. Reproduce el cambio con un test en `tests/test_cub_sheet.py` o `tests/test_payments.py`,
   con el fragmento mínimo de la respuesta. Después corrige el parser.
4. Comprueba el valor contra otra fuente antes de darlo por bueno.

## Límites

- Ante la duda, el parser debe fallar con `CubFetchError`. Un CUB equivocado cambia lo que
  se paga; un error solo obliga a cargarlo a mano.
- No relajes las comprobaciones de mes ni la de saltos mayores al 10 % para que pase.
- No guardes valores en la base: los confirma el dueño en Vivienda.
