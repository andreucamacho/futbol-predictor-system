import duckdb
from src.utils.db import get_db_connection

def build_team_features(conn: duckdb.DuckDBPyConnection) -> None:
    #Calculamos la forma reciente y promedios de goles de los ultimos 5 partidos para cada equipo sin data leakage
    print("🔄 Calculando features avanzadas (últimos 5 partidos)...")

    conn.execute("""
        CREATE OR REPLACE TABLE marts.fact_features AS
        WITH team_matches AS (
            -- Descomponemos cada partido en 2 filas: una para el local y otra para el visitante
            SELECT
                match_id,
                match_date,
                home_team_id AS team_id,
                home_goals AS goals_scored,
                away_goals AS goals_conceded,
                CASE
                    WHEN result_1x2 = '1' THEN 3
                    WHEN result_1x2 = 'X' THEN 1
                    ELSE 0
                END AS points
            FROM marts.fact_matches
            WHERE status = 'FINISHED'

            UNION ALL

            SELECT
                match_id,
                match_date,
                away_team_id AS team_id,
                away_goals AS goals_scored,
                home_goals AS goals_conceded,
                CASE
                    WHEN result_1x2 = '2' THEN 3
                    WHEN result_1x2 = 'X' THEN 1
                    ELSE 0
                END AS points
            FROM marts.fact_matches
            WHERE status = 'FINISHED'
        ),

        rolling_metrics AS (
            -- Métricas de los 5 partidos anteriores (excluyendo el actual) y cuántos partidos previos hay
            SELECT
                match_id,
                team_id,
                COUNT(*) OVER w AS n_prev,
                SUM(points) OVER w AS points_last_5,
                AVG(goals_scored) OVER w AS avg_goals_scored_last_5,
                AVG(goals_conceded) OVER w AS avg_goals_conceded_last_5
            FROM team_matches
            WINDOW w AS (
                PARTITION BY team_id
                ORDER BY match_date
                ROWS BETWEEN 5 PRECEDING AND 1 PRECEDING
            )
        )

        SELECT
            m.match_id,
            m.match_date,
            m.matchday,
            m.home_team_name,
            m.away_team_name,
            -- Partidos previos disponibles de cada equipo (para diagnosticar)
            COALESCE(h.n_prev, 0) AS home_prev_matches,
            COALESCE(a.n_prev, 0) AS away_prev_matches,
            -- Features del local: solo si tiene 5 partidos previos; si no, NULL
            CASE WHEN h.n_prev >= 5 THEN h.points_last_5 END AS home_points_last_5,
            CASE WHEN h.n_prev >= 5 THEN ROUND(h.avg_goals_scored_last_5, 2) END AS home_avg_goals_scored_last_5,
            CASE WHEN h.n_prev >= 5 THEN ROUND(h.avg_goals_conceded_last_5, 2) END AS home_avg_goals_conceded_last_5,
            -- Features del visitante
            CASE WHEN a.n_prev >= 5 THEN a.points_last_5 END AS away_points_last_5,
            CASE WHEN a.n_prev >= 5 THEN ROUND(a.avg_goals_scored_last_5, 2) END AS away_avg_goals_scored_last_5,
            CASE WHEN a.n_prev >= 5 THEN ROUND(a.avg_goals_conceded_last_5, 2) END AS away_avg_goals_conceded_last_5,
            -- Target / Objetivo
            m.result_1x2
        FROM marts.fact_matches m
        LEFT JOIN rolling_metrics h
            ON m.match_id = h.match_id AND m.home_team_id = h.team_id
        LEFT JOIN rolling_metrics a
            ON m.match_id = a.match_id AND m.away_team_id = a.team_id
        WHERE m.status = 'FINISHED'
        ORDER BY m.match_date ASC;
    """)

    total = conn.execute("SELECT COUNT(*) FROM marts.fact_features;").fetchone()[0]
    vacias = conn.execute("""
        SELECT COUNT(*) FROM marts.fact_features
        WHERE home_points_last_5 IS NULL OR away_points_last_5 IS NULL
    """).fetchone()[0]
    print(f"✅ Tabla marts.fact_features creada con {total} filas "
          f"({vacias} sin historial suficiente, no se usarán para entrenar).")

def run_feature_engineering():
    conn = get_db_connection()
    try:
        build_team_features(conn)
    finally:
        conn.close()

if __name__ == '__main__':
    run_feature_engineering()