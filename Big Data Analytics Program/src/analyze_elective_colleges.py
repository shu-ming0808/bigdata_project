"""Compare existing elective sequence clusters by starting college, aggregates only.

This does not refit clusters or claim to adjust supply differences. No student IDs,
database writes, or edits to the manually maintained progress Markdown are needed.
"""
from pathlib import Path
import argparse
import hashlib
import json

import numpy as np
import pandas as pd

from pathway_methods import COLLEGES, markdown_table

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'outputs/elective_sequences_non_english_major'


def aggregate_colleges(data):
    required = {'cluster', 'department_code', 'term_code', 'n'}
    if not required.issubset(data.columns):
        raise ValueError(f'Missing columns: {required - set(data.columns)}')
    data = data.copy()
    data['n'] = pd.to_numeric(data.n, errors='raise')
    data['cluster'] = pd.to_numeric(data.cluster, errors='raise').astype(int)
    if (data.n.le(0) | data.n.mod(1).ne(0)).any():
        raise ValueError('Counts must be positive integers')
    if not data.cluster.between(0, 8).all():
        raise ValueError('Expected the existing clusters 0 through 8')
    k = int(data.cluster.max())
    if k < 1:
        raise ValueError('At least one participating cluster is required')
    data['college'] = data.department_code.astype(str).str.strip().str[:1].map(COLLEGES).fillna('未知學院')
    counts = data.pivot_table(index='college', columns='cluster', values='n', aggfunc='sum', fill_value=0)
    counts = counts.reindex(columns=range(k + 1), fill_value=0).astype(int)
    ordering = [v for v in COLLEGES.values() if v in counts.index]
    if '未知學院' in counts.index:
        ordering.append('未知學院')
    counts = counts.loc[ordering]
    totals = counts.sum(axis=1)
    ever = counts.loc[:, 1:k].sum(axis=1)
    pct_all = counts.div(totals, axis=0).mul(100)
    pct_ever = counts.loc[:, 1:k].div(ever.replace(0, np.nan), axis=0).mul(100)
    composition = counts.div(counts.sum(axis=0).replace(0, np.nan), axis=1).mul(100)
    summary = pd.DataFrame({'students': totals, 'never': counts[0], 'ever': ever,
                            'ever_pct': 100 * ever / totals})
    top = counts.loc[:, 1:k].idxmax(axis=1)
    summary['most_common_participating_cluster'] = top.where(ever.gt(0))
    summary['top_cluster_n'] = [int(counts.loc[c, top[c]]) if ever[c] else 0 for c in counts.index]
    summary['top_cluster_pct_among_participants'] = 100 * summary.top_cluster_n / ever.replace(0, np.nan)
    assert int(counts.to_numpy().sum()) == int(data.n.sum())
    assert np.allclose(pct_all.sum(axis=1), 100)
    assert np.allclose(pct_ever.loc[ever.gt(0)].sum(axis=1), 100)
    assert np.allclose(composition.loc[:, counts.sum(axis=0).gt(0)].sum(axis=0), 100)
    return data, counts, pct_all, pct_ever, composition, summary


def chart(percentages, totals, path):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.font_manager import FontProperties
    plt.rcParams['font.family'] = FontProperties(fname='C:/Windows/Fonts/kaiu.ttf').get_name()
    plt.rcParams['axes.unicode_minus'] = False
    colors = ['#d6d6d6', '#4477aa', '#ee6677', '#228833', '#ccbb44',
              '#66ccee', '#aa3377', '#555555', '#ddaa77']
    fig, ax = plt.subplots(figsize=(10.8, 5.5))
    left = np.zeros(len(percentages))
    for cluster in percentages.columns:
        values = percentages[cluster].to_numpy()
        ax.barh(range(len(values)), values, left=left, height=.65,
                color=colors[int(cluster)], label='八期未參與' if cluster == 0 else f'群{cluster}')
        left += values
    ax.set_yticks(range(len(percentages)), [f'{c}（n={int(totals[c]):,}）' for c in percentages.index])
    ax.invert_yaxis()
    ax.set_xlim(0, 100)
    ax.set_xlabel('各學院分析樣本中的比例（%）', fontsize=12)
    ax.set_title('各學院的英語專業選修修課群別組成', fontsize=15, pad=12)
    ax.spines[['top', 'right']].set_visible(False)
    ax.legend(ncol=5, loc='upper center', bbox_to_anchor=(.5, -.15), frameon=False)
    fig.tight_layout()
    fig.savefig(path, dpi=220, bbox_inches='tight')
    plt.close(fig)


def main(output_dir=OUT):
    OUT=Path(output_dir)
    source = OUT / 'cluster_department_cohort.csv'
    manual = ROOT / '第二次進度.md'
    before = hashlib.sha256(manual.read_bytes()).hexdigest() if manual.exists() else None
    raw = pd.read_csv(source, dtype={'department_code': str, 'term_code': str})
    data, counts, pct_all, pct_ever, composition, summary = aggregate_colleges(raw)
    expected = json.loads((OUT / 'summary.json').read_text(encoding='utf-8'))
    assert summary.students.sum() == expected['students']
    assert summary.never.sum() == expected['never_selected_elective']
    assert summary.ever.sum() == expected['ever_selected_elective']
    for name, value in [('college_cluster_counts', counts), ('college_cluster_pct_all', pct_all),
                        ('college_cluster_pct_participants', pct_ever),
                        ('cluster_college_composition_pct', composition), ('college_summary', summary)]:
        value.rename_axis('college').round(4).to_csv(OUT / f'{name}.csv', encoding='utf-8-sig')

    excluded=not expected.get('include_english_major',True)
    if excluded:
        assert not data.department_code.eq('1002').any()
    chart(pct_all, summary.students, OUT / 'college_cluster_composition.png')

    table = summary[['students', 'never', 'ever', 'ever_pct', 'most_common_participating_cluster',
                     'top_cluster_pct_among_participants']].reset_index().rename(columns={
        'college': '學院', 'students': '分析人數', 'never': '八期未參與', 'ever': '曾參與',
        'ever_pct': '曾參與比例%', 'most_common_participating_cluster': '參與者最多的群',
        'top_cluster_pct_among_participants': '該群占參與者%'})
    table['參與者最多的群'] = table['參與者最多的群'].map(lambda x: f'群{int(x)}' if pd.notna(x) else '無')
    matrix = pct_ever.round(1).rename(columns=lambda x: f'群{x}').reset_index().rename(columns={'college': '學院'})
    report = f'''# 各學院的英語專業選修修課模式

這次沿用既有八期序列分群，查看各學院由哪些修課群組成，沒有重新分群，也尚未調整供給。
分析樣本共{int(summary.students.sum()):,}人，八期未參與{int(summary.never.sum()):,}人，曾參與{int(summary.ever.sum()):,}人。

## 各學院有多少人曾經參與？

{markdown_table(table.round(1))}

分析人數是現有固定八期樣本，不是全校在校生人數；曾參與比例的分母為該學院分析人數。

![各學院群別比例](college_cluster_composition.png)

## 只看曾參與學生，各群占多少？

{markdown_table(matrix)}

這張表的分母改為各學院曾參與者，每列加總約100%，四捨五入可能有誤差。
群號對應本次分析的代表序列，不能把群號當成由低到高的排名，也不能與舊分群逐號對照。

## 分析範圍

{'主分析已排除八期內曾屬英美系的學生，並在排除後重新估計序列分群。' if excluded else '本次包含英美系學生，作為原始口徑的比較。'}
這份學院分析沿用同目錄的分群結果，不再按各學院重新分群。
排除英美系仍不代表供給差異已消除；同學院各系仍可能有不同課程環境。

## 分類與解讀

學院依學生首次可見學期的系所分類，一人只計一次；中途轉系不重新分配。
沿用專案pathway_methods.py的COLLEGES代碼首碼對照；未辨識代碼保留「未知學院」。
這不是逐年正式學院隸屬核對；本次未知學院{int(summary.loc['未知學院', 'students']) if '未知學院' in summary.index else 0}人。
群別分母、各院群數及各群學院組成分別保存在同目錄CSV；沒有輸出學生識別碼。

這一步回答「哪些修課模式集中在哪些學院」，還沒有估計課程提早或延後開設的影響。
若後續研究課程位移，須另外核對實際調整時點、適用批次、先修及選課規則；
只把既有序列往左或往右移，僅能檢查距離與分群對時間位置的敏感度，不能產生政策效果。
'''
    (OUT / 'college_analysis.md').write_text(report, encoding='utf-8')
    metadata = {'students': int(summary.students.sum()), 'ever': int(summary.ever.sum()),
                'never': int(summary.never.sum()), 'source_sha256': hashlib.sha256(source.read_bytes()).hexdigest(),
                'refitted_clusters': False, 'supply_adjusted': False, 'learner_rows_exported': False,
                'manual_markdown_unchanged': before == (hashlib.sha256(manual.read_bytes()).hexdigest() if manual.exists() else None)}
    assert metadata['manual_markdown_unchanged']
    (OUT / 'college_checks.json').write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding='utf-8')
    print(table.round(1).to_string(index=False))
    print('\nChecks: ' + json.dumps(metadata, ensure_ascii=False))


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input-dir',type=Path,default=OUT)
    main(parser.parse_args().input_dir)
