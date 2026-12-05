import numpy as np
import pandas as pd

D = 'data/powerbi/'
m, p = pd.read_csv(D + 'fact_matches.csv'), pd.read_csv(D + 'fact_predictions.csv')
ma, pa = pd.read_csv('fact_matches_antes.csv'), pd.read_csv('fact_predictions_antes.csv')
fallos = 0


def check(ok, texto):
    global fallos
    print(('✅' if ok else '❌'), texto)
    fallos += (not ok)


print('--- fact_matches ---')
check(len(m) == len(ma), f'Filas: {len(m)} (antes {len(ma)})')
check(list(m.columns) == list(ma.columns), 'Mismas columnas que antes')
check(m['match_id'].is_unique, 'match_id sin duplicados')
check(m['matchday'].between(1, 38).all(), 'Jornadas entre 1 y 38 (una sola temporada)')
check((m.groupby('matchday').size() == 10).all(), 'Cada jornada tiene 10 partidos')
fin = m[m['status'] == 'FINISHED']
check(fin['result_1x2'].notna().all(), 'Todos los partidos FINISHED tienen resultado')
print(f"ℹ️ Última jornada FINISHED: {fin['matchday'].max()} | jugados {len(fin)} | pendientes {len(m) - len(fin)}")

print('\n--- fact_predictions ---')
check(p['match_id'].is_unique, 'match_id sin duplicados')
check(set(p['match_id']) <= set(m['match_id']), 'Todos sus partidos están en fact_matches')
faltan = set(pa.columns) - set(p.columns)
check(not faltan, f'No faltan columnas respecto a antes {sorted(faltan) if faltan else ""}')
print('ℹ️ Columnas nuevas:', sorted(set(p.columns) - set(pa.columns)))

escala = 100 if p['prob_1'].max() > 1.5 else 1
escala_antes = 100 if pa['prob_1'].max() > 1.5 else 1
suma = p[['prob_1', 'prob_X', 'prob_2']].dropna().sum(axis=1)
check(np.allclose(suma, escala, atol=0.3 if escala == 100 else 0.003), f'Las probabilidades suman {escala}')
check(escala == escala_antes, 'Misma escala de probabilidades que antes')

pend = p[p['result_1x2'].isna()]
check(len(pend) == len(m) - len(fin), f'Pendientes en predicciones: {len(pend)} (en matches: {len(m) - len(fin)})')
print(f"ℹ️ Pendientes con predicción: {pend['prob_1'].notna().sum()}/{len(pend)}")

jug = p[p['result_1x2'].notna()]
ev = jug['is_correct'].dropna()
print(f"ℹ️ Jugados {len(jug)} | con predicción previa guardada {len(ev)}"
      + (f" | accuracy {ev.mean():.1%}" if len(ev) else ''))
check(len(ev) > 0, 'Hay partidos jugados con predicción previa (registro / backtest funcionando)')
check(ev.mean() < 0.65 if len(ev) else True, 'Accuracy no sospechosamente alta (menor del 65 %)')
if 'source' in p.columns:
    print('ℹ️ Origen de las predicciones:', p['source'].value_counts(dropna=False).to_dict())

print('\n--- otros archivos ---')
log = pd.read_csv(D + 'prediction_log.csv')
check(log['match_id'].is_unique, f'prediction_log sin duplicados ({len(log)} filas)')
t = pd.read_csv(D + 'dim_teams.csv')
check(len(t) == 20, f'dim_teams: {len(t)} equipos')

try:
    b, ba = pd.read_csv(D + 'backtest_metrics.csv'), pd.read_csv('backtest_metrics_antes.csv')

    def resumen(df):
        return df['aciertos'].sum() / df['n'].sum(), df['log_loss_sum'].sum() / df['n'].sum(), int(df['n'].sum())

    act = b[pd.to_datetime(b['inicio']) >= pd.Timestamp('2026-08-01')]
    print('\n--- backtest sobre la temporada actual (comparación justa) ---')
    print('Antes: accuracy %.1f%% | log loss %.4f | %d partidos' % ((resumen(ba)[0] * 100,) + resumen(ba)[1:]))
    print('Ahora: accuracy %.1f%% | log loss %.4f | %d partidos' % ((resumen(act)[0] * 100,) + resumen(act)[1:]))
except FileNotFoundError as e:
    print('ℹ️ Sin backtest para comparar:', e)

print('\n' + ('✅ TODO CORRECTO' if fallos == 0 else f'❌ {fallos} comprobaciones fallidas'))