# Project QA manifest

Этот документ фиксирует статические метрики качества проекта. Он не присваивает staging-ready: Docker validation остаётся отдельным обязательным шагом.

- Stage: `7.16`
- Python files: `517`
- Markdown docs: `58`
- Test files: `96`
- Test functions: `696`
- Response messages: `74051`
- Intent rules: `74000`
- Regex patterns: `150876`
- Доступность Docker проверяет `scripts/preflight.sh --docker` в целевой среде.
- Manifest passed: `true`

## Status

- `local_quality_artifacts_present`: `true`
- `docker_validation_passed`: `false`
- `staging_ready`: `false`
- `production_ready`: `false`

## Required docs

Все обязательные документы присутствуют.

## Проверка

```bash
python scripts/project_qa_manifest.py --check
```
