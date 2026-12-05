import pandas as pd

D = 'data/powerbi/'
m, p = pd.read_csv(D + 'fact_matches.csv'), pd.read_csv(D + 'fact_predictions.csv')

print('--- 1. Partido con resultado pero sin estado FINISHED ---')
x = m[(m['status'] != 'FINISHED') & m['result_1x2'].notna()]
print(x[['match_id', 'matchday', 'status', 'home_team_name', 'away_team_name',
         'home_goals', 'away_goals', 'result_1x2']].to_string(index=False))

print('\n--- 2. Filas cuyas probabilidades no suman 100 ---')
s = p[['prob_1', 'prob_X', 'prob_2']].sum(axis=1)
mal = p[s.notna() & ((s - 100).abs() > 0.3)]
print('Cantidad:', len(mal))
print(mal[['match_id', 'matchday', 'source', 'prob_1', 'prob_X', 'prob_2']].head(10).to_string(index=False))
print(mal['source'].value_counts(dropna=False).to_dict())

print('\n--- 3. Jugados sin predicción previa ---')
j = p[p['result_1x2'].notna() & p['is_correct'].isna()]
print('Cantidad:', len(j))
print(j.groupby('matchday').size().to_string())
print('Con historial suficiente (5+ partidos previos los dos equipos):',
      int(((j['home_prev_matches'] >= 5) & (j['away_prev_matches'] >= 5)).sum()))