-- Примеры запросов для DuckDB. Выполняйте после загрузки соответствующих представлений
-- скриптом Исходный_код/Анализ.py.

-- 1. Заказы по тарифам и статусам. Заказ не равен успешной оплате.
SELECT product_id, status, COUNT(*) AS order_count,
       COUNT(DISTINCT user_id) AS unique_users
FROM orders
GROUP BY product_id, status
ORDER BY product_id, order_count DESC;

-- 2. Результаты транзакций отдельно от статусов заказов.
SELECT status, COUNT(*) AS transaction_count
FROM transactions
GROUP BY status
ORDER BY transaction_count DESC;

-- 3. Структура подписок. Одна запись не обязательно соответствует одному уникальному клиенту.
SELECT product_id, COUNT(*) AS subscription_rows,
       COUNT(DISTINCT user_id) AS unique_users
FROM subscribe
GROUP BY product_id
ORDER BY subscription_rows DESC;

-- 4. Несколько аккаунтов на одном устройстве требуют предварительной безопасной агрегации.
-- Не публикуйте идентификаторы устройств или совпадения на уровне отдельных людей.
