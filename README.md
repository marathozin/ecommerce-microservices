# E-Commerce API

REST API интернет-магазина на FastAPI. Монолитная архитектура с модульной структурой, готовая к декомпозиции на микросервисы.

## Стек

- **FastAPI** - веб-фреймворк
- **SQLAlchemy 2.0** (async) + **asyncpg** - работа с БД
- **PostgreSQL** - основная база данных
- **Redis** - кэш каталога товаров, хранение refresh-токенов, blacklist access-токенов
- **Alembic** - миграции
- **PyJWT** + **pwdlib** - аутентификация и хэширование паролей
- **Pydantic v2** - валидация данных
- **Docker Compose** - оркестрация сервисов

## Возможности

- Регистрация и аутентификация через JWT (access + refresh токены)
- Инвалидация токенов при logout через Redis blacklist
- Две роли: `admin` и `customer`
- Каталог товаров с фильтрацией по категориям и пагинацией
- Вложенные категории (дерево произвольной глубины)
- Управление заказами: создание, смена статуса, отмена
- Кэширование каталога в Redis
- Изменение остатков при создании и отмене заказа


## Быстрый старт

### Через Docker Compose

```bash
git clone https://github.com/your-username/ecommerce-microservices.git
cd ecommerce-microservices

cp .env.example .env

docker compose up --build -d
```

Применить миграции:

```bash
docker compose exec app alembic revision --autogenerate -m "init"
docker compose exec app alembic upgrade head
```

API доступен на `http://localhost:8000`  
Swagger UI: `http://localhost:8000/docs`

### Локальный запуск

**Требования:** Python 3.12+, PostgreSQL, Redis

```bash
python -m venv .venv
source .venv/bin/activate

pip install -r requirements.txt

cp .env.example .env

alembic revision --autogenerate -m "initial commit"
alembic upgrade head

uvicorn app.main:app --reload
```

## API

Полная документация доступна в Swagger UI по адресу `/docs` после запуска.

| Метод | URL | Описание |
|---|---|---|
| POST | `/api/v1/auth/register` | Регистрация |
| POST | `/api/v1/auth/login` | Логин |
| POST | `/api/v1/auth/refresh` | Обновление токена |
| POST | `/api/v1/auth/logout` | Логаут |
| GET | `/api/v1/users/me` | Свой профиль |
| PATCH | `/api/v1/users/me` | Обновить профиль |
| GET | `/api/v1/users/` | Список пользователей |
| PATCH | `/api/v1/users/{id}` | Редактировать пользователя |
| GET | `/api/v1/categories/` | Дерево категорий |
| POST | `/api/v1/categories/` | Создать категорию |
| PATCH | `/api/v1/categories/{id}` | Редактировать категорию |
| DELETE | `/api/v1/categories/{id}` | Удалить категорию |
| GET | `/api/v1/products/` | Список товаров |
| GET | `/api/v1/products/{id}` | Товар по ID |
| POST | `/api/v1/products/` | Создать товар |
| PATCH | `/api/v1/products/{id}` | Редактировать товар |
| DELETE | `/api/v1/products/{id}` | Удалить товар (soft) |
| GET | `/api/v1/orders/` | Список заказов |
| GET | `/api/v1/orders/{id}` | Заказ по ID |
| POST | `/api/v1/orders/` | Создать заказ |
| PATCH | `/api/v1/orders/{id}/status` | Сменить статус заказа |
| DELETE | `/api/v1/orders/{id}` | Отменить заказ |

## Тесты

```bash
# Создать тестовую БД
createdb ecommerce_test

# Настроить .env.test (скопировать из .env и сменить POSTGRES_DB)
cp .env.example .env.test

# Запустить тесты
pytest
```

Тесты используют PostgreSQL в отдельной БД и FakeRedis.