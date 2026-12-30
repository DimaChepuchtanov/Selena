# Selena Znaju — React frontend

Перенос страниц проекта **DimaChepuchtanov/Selena**, ветка `create-catalog` (проверено 04.11.2026), на React 19, React Router 7 и Vite 7.

## Что перенесено

| Django template | React route | Реализация |
| --- | --- | --- |
| `pages/templates/home.html` | `/` | Главная, витрина, категории, фон, декоративные карты, блок автора |
| `identity/templates/auth.html` | `/auth`, `/reg` | Формы входа/регистрации, переключение вкладок, CSRF + POST в Django |
| Личный кабинет | `/profile` | Корзина, адреса доставки, история заказов, мессенджеры |
| `catalog/templates/catalog.html` | `/catalog` | Категории, поиск, сортировка и фильтр наличия с сохранением в URL |
| `catalog/templates/product.html` | `/product/:id` | Галерея, характеристики, остаток, цена, количество и добавление в корзину |

Поддерживаются старые ссылки `/catalog.html`, `/product.html?slug=<uuid>` (миграционный маршрут).

## Быстрый запуск

1. Скопируйте папку **frontend** в корень Django-репозитория, рядом с `manage.py`.
2. В терминале из корня проекта выполните:

   ```bash
   cd frontend
   cp .env.example .env  # Windows: copy .env.example .env
   npm install
   npm run assets         # скопировать существующие SVG, JPEG и PNG из Django static/
   npm run dev
   ```

3. Откройте `http://localhost:5173`.
4. Django API должен работать по `http://localhost:8000`. Если другой адрес, измените `DJANGO_ORIGIN` в `frontend/.env` и перезапустите Vite.

Ключевые команды:

```bash
npm run dev       # Vite development server
npm run build     # сборка в frontend/dist
npm run preview   # просмотр production-сборки
npm run assets    # скопировать картинки из Django-приложений в frontend/public/static/img
```

**Node.js:** используйте Node.js 20.19+ или Node.js 22.12+ для Vite 7.

## Папки

```text
frontend/
├── public/
│   ├── images/default-cover.png          # наша звёздная заглушка
│   ├── images/catalog/                 # перенесённые SVG каталога
│   └── static/img/                    # фотографии из Django после npm run assets
├── scripts/copy-django-assets.mjs
├── src/
│   ├── api/                            # Django API + CSRF
│   ├── components/                     # шапка, карточка, картинки, корзина
│   ├── context/ShopContext.jsx         # временная корзина и избранное
│   ├── hooks/useProducts.js            # загрузка с отменой предыдущего запроса
│   ├── pages/                          # 5 страниц React
│   ├── styles/                         # каталог из оригинального CSS + дополнительные стили
│   ├── utils/format.js                 # нормализация API
│   ├── App.jsx                         # маршруты
│   └── main.jsx                        # точка входа
├── vite.config.js
└── package.json
```

## Связь с Django

### Каталог

- `GET /api/catalog/` возвращает два раздела с полями `id`, `name` и `code`. Коды разделов — `cards` и `accessories`.
- `GET /api/catalog/<catalog_id>` возвращает опубликованные товары с UUID, названием, описанием, ценой, остатком и обложкой. Если обложка не назначена, используется первая фотография. При отсутствии фотографий поле `image` равно `null`.
- `GET /api/catalog/products/<uuid>/` возвращает карточку с характеристиками и галереей. Для черновика или неизвестного UUID сервер отвечает HTTP 404.

React загружает товары выбранных разделов. Поиск по названию и описанию, фильтр наличия и сортировка выполняются в браузере. При переходе из каталога в карточку ссылка «Вернуться в каталог» восстанавливает параметры поиска.

Редактор в `/manage` отправляет в `PATCH` только изменённые поля. Загрузка фотографий выполняется отдельными запросами. Если загрузка прервётся, уже сохранённые правки останутся в базе. Новый товар останется в черновиках до успешной загрузки.

### Проверка каталога в браузере

1. Используйте отдельную пустую базу разработки. В корне проекта установите зависимости из `requirements.dev.txt`, выполните `python manage.py migrate` и `python -m playwright install chromium`. Для уже установленного Edge можно задать `SELENA_BROWSER_CHANNEL=msedge` и пропустить установку Chromium.
2. Задайте `SELENA_PROFILE_TEST=1` и временный пароль `SELENA_PROFILE_TEST_PASSWORD`. Выполните `python manage.py seed_profile_browser` один раз для этой базы.
3. Запустите Django и Vite. В том же окружении с тестовым паролем запустите `python frontend/tests/catalog.browser.py` из корня проекта. По умолчанию тест обращается к `http://localhost:5173`. Другой адрес задаётся в `SELENA_E2E_URL`.

### Аккаунт и корзина

**Авторизация.** Клиент получает CSRF-токен через `GET /user/csrf/` и отправляет форму на `POST /user/auth/` или `POST /user/reg/`. После входа React запрашивает `GET /api/me/` и возвращает пользователя на исходную страницу или в личный кабинет.

**Личный кабинет.** Запросы из `src/api/profile.js` используют общий префикс `/api/profile/`. Django направляет `cart/` в приложение `cart`, `delivery/` в `delivery`, `orders/` в `orders`, а `messengers/` в `notifications`. Старый адрес `/profile/` перенаправляет пользователя на страницу React с учётом сессии.

**Корзина.** После входа клиент объединяет гостевые позиции с корзиной пользователя через `POST /api/profile/cart/merge/`.

## Изображения

`public/images/default-cover.png` — заглушка, созданная ранее: созвездие и подпись «Тут будет обложка». Она используется, если Django не прислал фото или пришёл битый URL.

Оригинальные изображения главной, фонов и авторизации физически остаются в Django-репозитории, поэтому после размещения `frontend/` рядом с `pages/`, `catalog/`, `identity/` **обязательно** выполните `npm run assets` (отсюда копируются фотографии и фоны). Без этого главный экран отобразит fallback, а некоторые текстуры фона будут упрощены.

## Развёртывание с Django

- В разработке Vite проксирует `/api`, `/user`, `/media`, `/static` на `DJANGO_ORIGIN`.
- В production используйте `npm run build` и раздавайте `frontend/dist/` как SPA, а `/api/*`, `/user/*`, `/media/*`, `/static/*` направляйте в Django / хранилище статики.
- Для React-маршрутов (`/catalog`, `/product/...`, `/profile`, `/auth`, `/reg`) сервер должен отдавать `frontend/dist/index.html`, **кроме** Django `/api/*` и `/user/*`.
- Не смешивайте маршруты старых Django-шаблонов и нового SPA на одном и том же пути без явного разделения через nginx/Django fallback. Сначала настройте проксирование и проверьте авторизацию.
- Админку `/admin/` оставить в Django.

## Проверки перед продакшеном

- [ ] `npm install && npm run build` на машине с доступом к npm (в среде подготовки не удалось скачать npm-зависимости).
- [ ] `npm run assets` с полным Django-репозиторием, проверить реальные фото на главной.
- [ ] Проверить редактор, каталог и переход в корзину через `frontend/tests/catalog.browser.py` на тестовой базе.
- [ ] Проверить CSRF + сессии и отказы в доступе к личным данным.
- [ ] Проверить frontend на мобильных экранах.
