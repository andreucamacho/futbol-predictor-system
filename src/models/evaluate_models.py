import os
import numpy as np
import duckdb
import pandas as pd
import joblib

from sklearn.base import clone
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import RandomForestClassifier, GradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, log_loss
from sklearn.model_selection import TimeSeriesSplit
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from xgboost import XGBClassifier
from src.utils.db import get_db_connection

# Debe ser idéntica a la lista de export_for_powerbi.py
FEATURE_COLS = [
    'home_points_last_5',
    'home_avg_goals_scored_last_5',
    'home_avg_goals_conceded_last_5',
    'away_points_last_5',
    'away_avg_goals_scored_last_5',
    'away_avg_goals_conceded_last_5',
]

#Mapeo de labels (XGBoost requiere valores numericos 0,1,2)
LABEL_MAP = {'1': 0, 'X': 1, '2': 2}
INV_LABEL_MAP = {0: '1', 1: 'X', 2: '2'}
N_SPLITS = 5

def load_data(conn: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    #Cargamos las features de la BBDD DuckDB y quitamos las filas sin historial suficiente
    print("🔄 Cargando dataset para evaluación de modelos...")
    df = conn.execute("SELECT * FROM marts.fact_features ORDER BY match_date ASC;").df()
    total = len(df)
    df = df.dropna(subset=FEATURE_COLS + ['result_1x2']).reset_index(drop=True)
    print(f"ℹ️ {len(df)} partidos usables ({total - len(df)} descartados por falta de historial)")
    return df

def prepare_splits(df: pd.DataFrame):
    #Se mantiene por compatibilidad con otros scripts (corte simple 80/20, sin mezclar fechas)
    X = df[FEATURE_COLS]
    y = df['result_1x2'].map(LABEL_MAP)
    split_idx = int(len(df) * 0.8)
    X_train, X_test = X.iloc[:split_idx], X.iloc[split_idx:]
    y_train, y_test = y.iloc[:split_idx], y.iloc[split_idx:]
    return X_train, X_test, y_train, y_test, FEATURE_COLS, INV_LABEL_MAP

def walk_forward(model, X, y, n_splits=N_SPLITS):
    #Entrena siempre con el pasado y evalua con el tramo siguiente; junta todas las predicciones
    probs = np.zeros((len(X), 3))
    evaluado = np.zeros(len(X), dtype=bool)

    for tr, te in TimeSeriesSplit(n_splits=n_splits).split(X):
        m = clone(model)
        m.fit(X.iloc[tr], y.iloc[tr])
        p = np.zeros((len(te), 3))
        p[:, list(m.classes_)] = m.predict_proba(X.iloc[te])
        probs[te] = p
        evaluado[te] = True

    y_ok = y.to_numpy()[evaluado]
    p_ok = probs[evaluado]
    acc = accuracy_score(y_ok, p_ok.argmax(axis=1))
    ll = log_loss(y_ok, p_ok, labels=[0, 1, 2])
    return acc, ll, int(evaluado.sum())

def run_model_benchmark():
    conn = get_db_connection()
    try:
        df = load_data(conn)
    finally:
        conn.close()

    if df.empty:
        print("⚠️ No hay datos en marts.fact_features.")
        return

    X = df[FEATURE_COLS]
    y = df['result_1x2'].map(LABEL_MAP).astype(int)

    # Candidatos de modelos a evaluar
    models = {
        "Regresión logística": make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000, C=0.5)),
        "Random Forest": RandomForestClassifier(n_estimators=100, max_depth=5, random_state=42),
        "Gradient Boosting": GradientBoostingClassifier(n_estimators=100, max_depth=3, learning_rate=0.05, random_state=42),
        "XGBoost": XGBClassifier(n_estimators=100, max_depth=3, learning_rate=0.05, random_state=42, eval_metric='mlogloss'),
    }

    print("\n" + "="*64)
    print("🏆 COMPARATIVA DE ALGORITMOS (validación temporal progresiva)")
    print("="*64)

    # Referencia: predecir siempre las frecuencias históricas (equivale a "gana el local")
    b_acc, b_ll, n_eval = walk_forward(DummyClassifier(strategy='prior'), X, y)
    print(f"Partidos evaluados: {n_eval}\n")
    print(f"{'Modelo':<22} | {'Accuracy':>9} | {'Log loss':>9}")
    print("-"*64)
    print(f"{'Referencia (frecuencias)':<22} | {b_acc:>9.2%} | {b_ll:>9.4f}")

    resultados = {}
    for name, model in models.items():
        acc, ll, _ = walk_forward(model, X, y)
        resultados[name] = (acc, ll)
        print(f"{name:<22} | {acc:>9.2%} | {ll:>9.4f}")

    # Se elige por log loss (calidad de las probabilidades), no por accuracy
    best_model_name = min(resultados, key=lambda k: resultados[k][1])
    best_acc, best_ll = resultados[best_model_name]

    print("\n" + "="*64)
    print(f"🥇 MEJOR MODELO: {best_model_name} | log loss {best_ll:.4f} | accuracy {best_acc:.2%}")
    if best_ll >= b_ll:
        print("⚠️ Ningún modelo mejora la referencia en log loss: las variables actuales aportan poco.")
    print("="*64)

    # El ganador se reentrena con TODOS los datos antes de guardarlo
    best_model_obj = clone(models[best_model_name])
    best_model_obj.fit(X, y)

    base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), '../../'))
    models_dir = os.path.join(base_dir, 'data', 'models')
    os.makedirs(models_dir, exist_ok=True)
    best_model_path = os.path.join(models_dir, 'best_model.joblib')

    joblib.dump(best_model_obj, best_model_path)
    print(f"\n💾 Mejor modelo guardado en: {best_model_path}")

if __name__ == '__main__':
    run_model_benchmark()