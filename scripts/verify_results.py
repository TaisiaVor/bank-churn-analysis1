"""Independent checks using csv, Decimal and statistics; pandas is not imported.

Run from any directory: python /path/to/project/scripts/verify_results.py
"""
from collections import Counter
import csv
from decimal import Decimal
import hashlib
import json
from pathlib import Path
from statistics import mean, median

ROOT = Path(__file__).resolve().parents[1]


def read_csv(path):
    with path.open(encoding='utf-8-sig', newline='') as stream:
        return list(csv.DictReader(stream))


raw = read_csv(ROOT / 'data/BankChurners.csv')
expected = json.loads((ROOT / 'artifacts/key_results.json').read_text(encoding='utf-8'))
regular = [row for row in raw if row['Card_Category'] != 'Staff']
staff = [row for row in raw if row['Card_Category'] == 'Staff']
churned = [row for row in regular if row['Attrition_Flag'] == 'Attrited Customer']
turnover = lambda rows: sum(int(row['Total_Trans_Amt']) for row in rows)
assert len({row['CLIENTNUM'] for row in raw}) == len(raw)
assert hashlib.sha256((ROOT / 'data/BankChurners.csv').read_bytes()).hexdigest() == expected['source_sha256']
assert len(raw) == expected['raw_rows']
assert len(regular) == expected['regular_clients']
assert len(staff) == expected['staff_quarantined']
assert len(churned) == expected['churned_clients']
assert len(churned) / len(regular) == expected['churn_rate']
assert turnover(regular) == expected['total_turnover']
assert turnover(churned) == expected['churned_turnover']

# Independently inspect the scale anomaly with exact decimal arithmetic.
fixed_count = exact_count = rounded_count = 0
clean = {row['CLIENTNUM']: row for row in read_csv(ROOT / 'artifacts/tables/clean_clients.csv')}
for row in raw:
    original = Decimal(row['Credit_Limit'])
    reconstructed = Decimal(row['Total_Revolving_Bal']) + Decimal(row['Avg_Open_To_Buy'])
    if abs(original - reconstructed) > Decimal('0.02'):
        fixed_count += 1
        difference = abs(original * 1000 - reconstructed)
        assert difference <= Decimal('0.51')
        if difference <= Decimal('0.02'):
            exact_count += 1
        else:
            rounded_count += 1
    if row['Card_Category'] != 'Staff':
        assert abs(Decimal(clean[row['CLIENTNUM']]['Credit_Limit']) - reconstructed) <= Decimal('0.02')
assert fixed_count == expected['credit_limits_fixed']
assert exact_count == expected['exact_scale_cases']
assert rounded_count == expected['rounded_scale_cases']

# Match profiles independently, without a DataFrame merge.
profile_fields = [key for key in raw[0] if key not in {
    'CLIENTNUM', 'Card_Category', 'Credit_Limit', 'Avg_Open_To_Buy', 'Avg_Utilization_Ratio'
}]
profiles = {tuple(row[key] for key in profile_fields): row['CLIENTNUM'] for row in regular}
for row in staff:
    matched_id = profiles[tuple(row[key] for key in profile_fields)]
    assert matched_id != row['CLIENTNUM']

historical_group = []
active_ids = set()
for row in regular:
    if int(row['Total_Trans_Ct']) <= 60 and Decimal(row['Total_Ct_Chng_Q4_Q1']) <= Decimal('0.50'):
        historical_group.append(row)
        if row['Attrition_Flag'] == 'Existing Customer':
            active_ids.add(row['CLIENTNUM'])
historical_churned = sum(row['Attrition_Flag'] == 'Attrited Customer' for row in historical_group)
assert len(historical_group) == expected['campaign_historical_clients']
assert historical_churned == expected['campaign_historical_churned']
assert historical_churned / len(historical_group) == expected['campaign_historical_churn_rate']
campaign = read_csv(ROOT / 'artifacts/tables/campaign_candidates.csv')
assert len(campaign) == len(active_ids) == expected['campaign_active_clients']
assert {row['CLIENTNUM'] for row in campaign} == active_ids
assert turnover(campaign) == expected['campaign_active_turnover']

# Recalculate each transaction-count segment without groupby or pd.cut.
counts, left_counts, left_turnover = Counter(), Counter(), Counter()
for row in regular:
    count = int(row['Total_Trans_Ct'])
    label = 'До 40' if count <= 40 else '41–60' if count <= 60 else '61–80' if count <= 80 else '81 и более'
    counts[label] += 1
    if row['Attrition_Flag'] == 'Attrited Customer':
        left_counts[label] += 1
        left_turnover[label] += int(row['Total_Trans_Amt'])
for row in read_csv(ROOT / 'artifacts/tables/segment_01.csv'):
    label = row['Транзакций за год']
    assert int(row['clients']) == counts[label]
    assert int(row['churned']) == left_counts[label]
    assert abs(float(row['churn_rate']) - left_counts[label] / counts[label]) < 1e-12
    assert int(row['lost_turnover']) == left_turnover[label]

comparisons = read_csv(ROOT / 'artifacts/tables/behavior_comparison.csv')
for field, label in [('Total_Trans_Ct', 'Транзакции за 12 месяцев, шт.'),
                     ('Total_Trans_Amt', 'Оборот за 12 месяцев, д.е.'),
                     ('Total_Ct_Chng_Q4_Q1', 'Q4/Q1 числа транзакций')]:
    comparison = next(row for row in comparisons if row[''] == label)
    for status, ru_status in [('Existing Customer', 'остались'), ('Attrited Customer', 'ушли')]:
        values = [float(row[field]) for row in regular if row['Attrition_Flag'] == status]
        assert abs(float(comparison[f'Среднее: {ru_status}']) - mean(values)) < 1e-8
        assert abs(float(comparison[f'Медиана: {ru_status}']) - median(values)) < 1e-12

notebook = json.loads((ROOT / '01_bank_churn_analysis.ipynb').read_text(encoding='utf-8'))
code_cells = [cell for cell in notebook['cells'] if cell['cell_type'] == 'code']
assert [cell['execution_count'] for cell in code_cells] == list(range(1, len(code_cells) + 1))
assert not any(output['output_type'] == 'error' for cell in code_cells for output in cell['outputs'])
images = [output for cell in code_cells for output in cell['outputs']
          if 'image/png' in output.get('data', {})]
assert len(images) == 4
figures = list((ROOT / 'artifacts/figures').glob('*.png'))
assert len(figures) == 4
for figure in figures:
    assert figure.read_bytes().startswith(b'\x89PNG\r\n\x1a\n')
report = (ROOT / 'report.html').read_text(encoding='utf-8')
assert 'data:image/png;base64,' in report
assert 'Декларация использования ИИ' in report

print('PASS: independent CSV/Decimal/statistics verification.')
print(f'Clients: {len(regular)}; churned: {len(churned)}; churned turnover: {turnover(churned)}.')
print(f'Fixed limits: {fixed_count}; Staff matches: {len(staff)}; active candidates: {len(campaign)}.')
print('PASS: notebook execution counters, four embedded charts and offline HTML report.')
