#!/usr/bin/env python3
"""Streaming, aggregate-only first-pass analysis for the product case."""
from __future__ import annotations
import argparse
import csv
from pathlib import Path
import duckdb

# Column order taken from the supplied DB structure export.
SCHEMAS = {
    "users": ["id","name","email","password","is_verified","created_at","updated_at","deleted_at","logout_at","trial_used_at","remna_id","remna_short_id","referrer_user_id","referal_balance","role","referral_config_id","dashamail_id","segment_id","ga4_client_id","is_was_guest","beta_tester","appmetrica_device_id","appmetrica_profile_id"],
    "product": ["id","name","gradient_color","limit_id","image_url","tap_url","created_at","amount","currency"],
    "orders": ["id","user_id","product_id","amount","status","created_at","updated_at","pre_payment","trial","period_id","provider_id"],
    "subscribe": ["id","user_id","product_id","expired_time","created_at","order_id","disabled_at","next_product_id","pre_payment","pre_payment_notification","next_period_id"],
    "transactions": ["id","order_id","amount","payment_link","status","raw_response_payment","created_at","updated_at"],
    "sessions": ["id","user_id","device_id","created_at","last_accessed_at","revoked_at","ip_address","user_agent","expired_at"],
    "adv_view_history": ["id","user_id","created_at"],
    "device_code": ["id","accepted_at","accepted_by_user_id","used_at","device_id","expires_at","created_at"],
}


def discover_file(root: Path, stem: str) -> Path | None:
    candidates = list(root.glob(f"{stem}.csv"))
    return candidates[0] if candidates else None


def register_csv(con: duckdb.DuckDBPyConnection, name: str, path: Path, columns: list[str]) -> None:
    # All fields are initially VARCHAR to avoid inference failures on mixed/empty values.
    col_types = {c: "VARCHAR" for c in columns}
    con.execute(
        f"CREATE OR REPLACE VIEW {name} AS SELECT * FROM read_csv(?, delim=';', header=false, columns=?, quote='\"', escape='\"', encoding='utf-8', nullstr='')",
        [str(path), col_types],
    )


def write_query(con, sql: str, out: Path) -> int:
    result = con.execute(sql).fetchdf()
    result.to_csv(out, index=False, encoding="utf-8-sig")
    return len(result)


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--data-dir", type=Path, default=Path("Данные/Исходные"))
    p.add_argument("--out-dir", type=Path, default=Path("Данные/Обработанные"))
    args = p.parse_args()
    args.out_dir.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect()
    loaded = []
    for table, columns in SCHEMAS.items():
        path = discover_file(args.data_dir, table)
        if not path:
            continue
        try:
            register_csv(con, table, path, columns)
            loaded.append(table)
            print(f"Загружена таблица: {table} <- {path.name}")
        except Exception as exc:
            print(f"Пропуск таблицы {table}: {exc}")

    summary = []
    for table in loaded:
        n = con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        summary.append((table, n))
    with (args.out_dir / "Количество_строк_в_таблицах.csv").open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f); w.writerow(["table", "rows"]); w.writerows(summary)

    if "product" in loaded:
        write_query(con, """SELECT id, name, amount, currency FROM product ORDER BY TRY_CAST(amount AS DOUBLE)""", args.out_dir / "Тарифы.csv")
    if "orders" in loaded:
        write_query(con, """SELECT COALESCE(status,'(empty)') AS status, COUNT(*) AS orders,
            COUNT(DISTINCT user_id) AS unique_users,
            ROUND(100.0*COUNT(*)/SUM(COUNT(*)) OVER(),2) AS share_pct
            FROM orders GROUP BY 1 ORDER BY orders DESC""", args.out_dir / "Заказы_по_статусам.csv")
        write_query(con, """SELECT product_id, COALESCE(status,'(empty)') AS status, COUNT(*) AS orders,
            COUNT(DISTINCT user_id) AS unique_users,
            ROUND(AVG(TRY_CAST(REPLACE(amount,',','.') AS DOUBLE)),2) AS avg_order_amount
            FROM orders GROUP BY 1,2 ORDER BY orders DESC""", args.out_dir / "Заказы_по_тарифам_и_статусам.csv")
    if "subscribe" in loaded:
        write_query(con, """SELECT product_id, COUNT(*) AS subscriptions,
            COUNT(DISTINCT user_id) AS unique_users,
            COUNT(*) FILTER (WHERE NULLIF(disabled_at,'') IS NOT NULL) AS rows_with_disabled_at
            FROM subscribe GROUP BY product_id ORDER BY subscriptions DESC""", args.out_dir / "Подписки_по_тарифам.csv")
    if "transactions" in loaded:
        write_query(con, """SELECT COALESCE(status,'(empty)') AS status, COUNT(*) AS transactions,
            ROUND(100.0*COUNT(*)/SUM(COUNT(*)) OVER(),2) AS share_pct
            FROM transactions GROUP BY 1 ORDER BY transactions DESC""", args.out_dir / "Транзакции_по_статусам.csv")
    if "users" in loaded:
        write_query(con, """SELECT COALESCE(role,'(empty)') AS role, COUNT(*) AS accounts,
            COUNT(*) FILTER (WHERE LOWER(is_verified) IN ('t','true','1')) AS verified_accounts,
            COUNT(*) FILTER (WHERE NULLIF(trial_used_at,'') IS NOT NULL AND trial_used_at NOT LIKE '1970-%') AS trial_used_accounts
            FROM users GROUP BY 1 ORDER BY accounts DESC""", args.out_dir / "Пользователи_по_ролям.csv")
    if "adv_view_history" in loaded:
        write_query(con, """SELECT COUNT(*) AS ad_view_events, COUNT(DISTINCT user_id) AS users_with_ad_views FROM adv_view_history""", args.out_dir / "Сводка_просмотров_рекламы.csv")

    print(f"Готово. Загружены таблицы: {', '.join(loaded) if loaded else 'нет'}")
    print(f"Агрегированные результаты сохранены: {args.out_dir.resolve()}")

if __name__ == "__main__":
    main()
