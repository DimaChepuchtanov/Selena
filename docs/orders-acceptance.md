# Приёмка feat/orders

Оформление включено только в development settings. В production API создания заказов выключен до интеграции доставки и оплаты.
Цена доставки не вычисляется; отображается стоимость товаров. Списание денег и отправка уведомлений не выполняются.
`ProductCard.stock` — доступное для новых заказов количество. При оформлении остаток уменьшается; при отмене до отправки возвращается один раз.
Старые заказы не получают фиктивный резерв. Товары с активным резервом нельзя удалить через админку (можно снять с публикации).
Предварительный расчёт действителен 15 минут; при изменении состава, количества или цены заказ отклоняется с 409.
Срок резерва пока не ограничен; автоматическое снятие неоплаченного резерва относится к этапу оплаты.

## Проверки

GitHub Actions: backend, frontend, production-settings, dependency-audit, vps-production-smoke.
По решению владельца проекта задание docker-smoke удалено. Старые Playwright сценарии сохранены для ручного запуска.

Для дополнительной браузерной проверки на чистом локальном development stack:
```bash
docker compose up -d --build
export SELENA_PROFILE_TEST_PASSWORD=$(python -c 'import secrets; print(secrets.token_urlsafe(24))')
export PROFILE_TEST_PRODUCT=$(docker compose exec -T -e SELENA_PROFILE_TEST=1 -e SELENA_PROFILE_TEST_PASSWORD web python manage.py seed_profile_browser | tail -n 1)
python -m pip install playwright==1.51.0
python -m playwright install chromium
python frontend/tests/orders.browser.py
```
Не использовать эти тестовые данные на рабочем сервере.
