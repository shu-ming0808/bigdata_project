"""Professional English electives only: chronological clustering and contextual supply."""
import argparse
import hashlib
import json
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.metrics import adjusted_rand_score,normalized_mutual_info_score
from english_taught_analysis import HERE,DEFAULT_MYSQL,frame
from student_data import student_term_data
from elective_sequence_methods import hamming,weighted_pam,weighted_silhouette,run_count
from pathway_methods import markdown_table

OUT=HERE/'outputs/elective_sequences_non_english_major'
Q=lambda sql:frame(DEFAULT_MYSQL,'codex-local','ncu_course_flow_1150012',sql)


def main(output_dir=None,include_english_major=False):
    OUT=Path(output_dir) if output_dir else (HERE/'outputs/elective_sequences' if include_english_major else globals()['OUT'])
    OUT.mkdir(parents=True,exist_ok=True)
    manual=HERE/'第二次進度.md'
    manual_hash=hashlib.sha256(manual.read_bytes()).hexdigest() if manual.exists() else None
    args=argparse.Namespace(mysql=DEFAULT_MYSQL,login_path='codex-local',database='ncu_course_flow_1150012',department_rules=HERE/'undergraduate_department_rules.json')
    print('Reading authorized records for elective-only trajectories.',flush=True)
    r,a,_=student_term_data(args,degree_scope='observed_undergraduate',exclude_english_major=False)
    r=r[r.term_code.le('1142')].copy();r['student_key']=r.student_key.astype(str)
    a=a[a.term_code.le('1142')].copy();a['student_key']=a.student_key.astype(str);a['offering_id']=a.offering_id.astype(str)
    meta=Q("""SELECT o.offering_id,o.term_code,o.course_code,o.course_name,o.department_code opening_department,
        o.course_attribute_raw attribute,o.teaching_language_raw language,r.instructor_count,r.degree_level_name degree,
        COALESCE(l.english_level,'') english_level FROM course_offerings o
        JOIN course_offering_raw r ON r.offering_row_id=o.offering_id
        LEFT JOIN offering_english_level l ON l.offering_id=o.offering_id
        WHERE o.term_code BETWEEN '1051' AND '1142' AND o.offering_status_raw='正常'""").fillna('')
    meta['offering_id']=meta.offering_id.astype(str)
    meta['professional']=~meta.course_code.str.startswith(('LN','CC','GS'))&~meta.course_name.str.contains('大一英文|進修英文|TOEIC|英文能力鑑定|英語能力鑑定',regex=True)&~meta.english_level.isin(['beginner','intermediate','advanced'])
    meta['solo']=meta.instructor_count.str.strip().eq('1')
    a=a[a.offering_id.isin(meta.loc[meta.solo,'offering_id'])].merge(meta[['offering_id','attribute']],on='offering_id',validate='many_to_one')
    first=r.groupby('student_key').order.min().rename('first_order')
    r=r.merge(first,on='student_key');r['position']=r.order-r.first_order+1
    counts=r[r.position.between(1,8)].groupby('student_key').size()
    eligible=counts[counts.eq(8)].index
    c=r[r.student_key.isin(eligible)&r.position.between(1,8)].copy()
    # Unknown language could conceal an elective; unknown R/E attributes could misclassify English.
    professional_ids=set(meta.loc[meta.professional,'offering_id'])
    unknown=a[a.selected&a.offering_id.isin(professional_ids)&(
        ~a.teaching_language.isin(['英語','國語','部份英語'])|
        (a.teaching_language.eq('英語')&~a.attribute.isin(['必修','選修'])))][['student_key','term_code']]
    unknown=unknown.merge(c[['student_key','term_code']],on=['student_key','term_code'],how='inner')
    bad=set(unknown.student_key);c=c[~c.student_key.isin(bad)].copy()
    english_major_students=set(c.loc[c.department_code.astype(str).str.strip().eq('1002'),'student_key'])
    removed_english_major=0 if include_english_major else len(english_major_students)
    if not include_english_major:
        # Exclude complete learners, not individual semesters; keep original first-visible alignment.
        c=c[~c.student_key.isin(english_major_students)].copy()
    print(f'Analysis sample: {c.student_key.nunique()} learners; English-major learners removed: {removed_english_major}.',flush=True)
    selected=a[a.selected&a.target&a.teaching_language.eq('英語')&a.attribute.eq('選修')].copy()
    perterm=selected.groupby(['student_key','term_code']).size().rename('elective_count')
    c=c.merge(perterm,on=['student_key','term_code'],how='left',validate='one_to_one');c['elective_count']=c.elective_count.fillna(0)
    offers=meta[meta.professional&meta.solo&meta.attribute.eq('選修')&meta.language.eq('英語')&meta.degree.eq('學士班')]
    supply=offers.groupby(['opening_department','term_code']).size().rename('home_supply').reset_index()
    c=c.merge(supply,left_on=['department_code','term_code'],right_on=['opening_department','term_code'],how='left',validate='many_to_one')
    c['home_supply']=c.home_supply.fillna(0)
    c['active']=c.elective_count.gt(0)
    c['context']=np.where(c.active,'E',np.where(c.home_supply.gt(0),'A','Z'))
    # E is observed participation even if home-department supply is zero: cross-department/degree offerings exist.
    patterns=c.assign(state=c.active.astype(int).astype(str)).pivot(index='student_key',columns='position',values='state').astype(str).agg(''.join,axis=1).rename('pattern')
    context=c.pivot(index='student_key',columns='position',values='context').astype(str).agg(''.join,axis=1).rename('context')
    inputs=patterns.to_frame().join(context)
    freq=inputs.groupby('pattern').size().rename('n').reset_index()
    freq.to_csv(OUT/'all_elective_patterns.csv',index=False,encoding='utf-8-sig')
    never=int(freq.loc[freq.pattern.eq('00000000'),'n'].sum())
    active=freq[freq.pattern.ne('00000000')].sort_values('pattern').reset_index(drop=True)
    sequences=active.pattern.tolist();w=active.n.to_numpy(int);d=hamming(sequences)
    candidates=[];solutions={}
    for k in range(2,9):
        medoids,labels,cost=weighted_pam(d,w,k)
        quality=weighted_silhouette(d,w,labels)
        sizes=np.bincount(labels,weights=w,minlength=k)
        candidates.append(dict(k=k,silhouette=quality,minimum_cluster_pct=100*sizes.min()/w.sum(),objective=cost))
        solutions[k]=(medoids,labels)
    print('Candidate cluster solutions completed.',flush=True)
    acceptable=[row for row in candidates if row['minimum_cluster_pct']>=5]
    chosen=max(acceptable or candidates,key=lambda row:row['silhouette'])['k']
    medoids,labels=solutions[chosen]
    active['cluster']=labels+1;active.to_csv(OUT/'cluster_pattern_counts.csv',index=False,encoding='utf-8-sig')
    pd.DataFrame(candidates).to_csv(OUT/'cluster_quality.csv',index=False,encoding='utf-8-sig')
    profiles=[]
    for j in range(chosen):
        keep=labels==j;p=active.loc[keep,'pattern'];weight=w[keep]
        profiles.append(dict(cluster=j+1,n=int(weight.sum()),pct_participants=100*weight.sum()/w.sum(),medoid=sequences[medoids[j]],
            mean_active_terms=np.average(p.map(lambda x:x.count('1')),weights=weight),
            mean_first_position=np.average(p.map(lambda x:x.index('1')+1),weights=weight),
            mean_reentries=np.average(p.map(lambda x:max(0,run_count(x)-1)),weights=weight)))
    pd.DataFrame(profiles).to_csv(OUT/'cluster_profiles.csv',index=False,encoding='utf-8-sig')
    # Frequency compression is exact for the objective and silhouette; subsample learners, not unique strings.
    rng=np.random.default_rng(20261202);stability=[]
    expanded_labels=np.repeat(labels,w)
    for b in range(10):
        sampled=rng.multivariate_hypergeometric(w,int(.8*w.sum()))
        present=sampled>0;indices=np.flatnonzero(present)
        sm,_,_=weighted_pam(d[np.ix_(present,present)],sampled[present],chosen)
        prediction=d[:,indices[sm]].argmin(axis=1)
        stability.append(float(adjusted_rand_score(np.repeat(labels,sampled),np.repeat(prediction,sampled))))
    # Compare clusters against total active terms without declaring predictive superiority.
    count_labels=np.repeat(active.pattern.map(lambda x:x.count('1')).to_numpy(),w)
    count_nmi=float(normalized_mutual_info_score(expanded_labels,count_labels))
    rows=inputs[inputs.pattern.ne('00000000')].copy()
    ctxfreq=rows.groupby('context').size().rename('n').reset_index().sort_values('context').reset_index(drop=True)
    cd=hamming(ctxfreq.context.tolist());cm,cl,_=weighted_pam(cd,ctxfreq.n.to_numpy(),chosen)
    lookup=dict(zip(ctxfreq.context,cl));lookup2=dict(zip(active.pattern,labels))
    context_ari=float(adjusted_rand_score(rows.pattern.map(lookup2),rows.context.map(lookup)))
    ctxfreq['cluster']=cl+1;ctxfreq.to_csv(OUT/'context_cluster_patterns.csv',index=False,encoding='utf-8-sig')
    membership=inputs.reset_index().merge(active[['pattern','cluster']],on='pattern',how='left',validate='many_to_one').set_index('student_key')
    assert membership.index.is_unique and len(membership)==len(inputs)
    membership['cluster']=membership.cluster.fillna(0).astype(int)
    c=c.merge(membership[['cluster']],left_on='student_key',right_index=True,validate='many_to_one')
    profiles_supply=c.groupby('cluster').agg(student_terms=('student_key','size'),home_supply_mean=('home_supply','mean'),
        home_no_supply_pct=('home_supply',lambda x:100*x.eq(0).mean()),participation_pct=('active',lambda x:100*x.mean())).reset_index()
    profiles_supply.to_csv(OUT/'cluster_supply_context.csv',index=False,encoding='utf-8-sig')
    # Group composition is diagnostic; departments and starting cohorts are not controlled by clustering.
    firstmeta=c[c.position.eq(1)][['student_key','department_code','term_code','cluster']]
    firstmeta.groupby(['cluster','department_code','term_code']).size().rename('n').reset_index().to_csv(OUT/'cluster_department_cohort.csv',index=False,encoding='utf-8-sig')
    nxt=c[['student_key','order','active','home_supply']].copy();nxt['order']-=1
    pair=c.merge(nxt,on=['student_key','order'],suffixes=('_from','_to'),validate='one_to_one')
    pair=pair[pair.active_from].copy();pair['next_supply']=np.where(pair.home_supply_to.gt(0),'同系可見供給大於0','同系可見供給為0')
    transition=pair.groupby('next_supply').agg(pairs=('student_key','size'),students=('student_key','nunique'),
        continuation_pct=('active_to',lambda x:100*x.mean()),nonparticipation_pct=('active_to',lambda x:100*(1-x.mean()))).reset_index()
    transition.to_csv(OUT/'continuation_by_supply.csv',index=False,encoding='utf-8-sig')
    period=c.groupby('position').agg(student_terms=('student_key','size'),participation_pct=('active',lambda x:100*x.mean()),
        no_home_supply_pct=('home_supply',lambda x:100*x.eq(0).mean())).reset_index()
    period.to_csv(OUT/'participation_supply_by_position.csv',index=False,encoding='utf-8-sig')
    same_count=[]
    for total,g in active.assign(total=active.pattern.map(lambda x:x.count('1'))).groupby('total'):
        ct=g.groupby('cluster').n.sum();same_count.append(dict(active_terms=int(total),n=int(g.n.sum()),clusters=int(len(ct)),largest_cluster_share_pct=100*ct.max()/ct.sum()))
    pd.DataFrame(same_count).to_csv(OUT/'clusters_within_same_count.csv',index=False,encoding='utf-8-sig')
    selected=selected.merge(c[['student_key','term_code']],on=['student_key','term_code'],how='inner')
    cross_dept=selected.offering_department_code.astype(str).ne(selected.department_code.astype(str))
    from elective_environment import describe_environment
    describe_environment(c, selected, supply, OUT)
    summary=dict(students=int(c.student_key.nunique()),calendar_complete_before_unknown=len(eligible),excluded_unknown=len(bad),
        excluded_english_major_after_unknown=removed_english_major,include_english_major=include_english_major,
        english_major_rule='exclude whole learner if department 1002 appears in any of the eight analysis terms',
        never_selected_elective=never,ever_selected_elective=int(w.sum()),unique_participating_patterns=len(active),k=chosen,
        distance='unnormalized Hamming over eight calendar-aligned observed positions',clustering='frequency-weighted PAM BUILD plus SWAP, best local swap convergence',
        silhouette=float(next(x['silhouette'] for x in candidates if x['k']==chosen)),
        subsample_ARI_mean=float(np.mean(stability)),subsample_ARI_range=[min(stability),max(stability)],
        participation_count_NMI=count_nmi,participation_vs_context_ARI=context_ari,
        cross_department_selection_pct=100*float(cross_dept.mean()),
        selected_when_home_supply_zero_pct=100*float(c.loc[c.active,'home_supply'].eq(0).mean()),
        source_scope='visible undergraduate students, solo professional electives; CC/GS/LN excluded; selected not necessarily passed',
        course_degree_scope='actual participation can include non-bachelor courses; supply proxy bachelor same-department only',
        causal_effect_estimated=False,learner_rows_exported=False)
    (OUT/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(summary,ensure_ascii=False),flush=True)
    print(pd.DataFrame(profiles).round(3).to_string(index=False),flush=True)
    description=(f"已排除八期內曾屬英美系的{removed_english_major:,}人；英美系原始紀錄仍保留於資料庫。" if not include_english_major else '本次為包含英美系的比較口徑。')
    brief=f'''# 英語專業選修序列：目前主分析

{description}
固定八期候選樣本{len(eligible):,}人，排除屬性不明{len(bad):,}人，再排除英美系後分析{summary['students']:,}人。
其中八期未參與{never:,}人，曾參與{int(w.sum()):,}人。僅代表本次完整八期可見樣本。

## 重新分群的結果

Hamming距離與頻數加權PAM重新估計，候選2至8群、每群至少占參與者5%；本次暫選{chosen}群。
輪廓係數{summary['silhouette']:.3f}，80%學生重抽10次的ARI平均{summary['subsample_ARI_mean']:.3f}。
群號重新編列，不能把新版群4直接當成舊版群4；搜尋上限仍為8群，不宣稱已確定最佳群數。

{markdown_table(pd.DataFrame(profiles).round(3))}

## 本系可見供給與續修

{markdown_table(transition.round(2))}

這是未調整背景的相鄰學期描述，同一學生可出現多次；本系沒開仍可能跨系修讀。
此結果沒有估計因果效果，也未把停修或未知成績當成學習失敗。
開課範圍1051–1151，學生序列及完整結果先截至1142。
各學院的新分群比例由analyze_elective_colleges.py產生，與包含英美系的舊結果分目錄保存。
'''
    (OUT/'英語選修序列_分析說明.md').write_text(brief,encoding='utf-8')
    assert manual_hash==(hashlib.sha256(manual.read_bytes()).hexdigest() if manual.exists() else None)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir',type=Path)
    parser.add_argument('--include-english-major',action='store_true',help='Sensitivity analysis; default excludes English majors.')
    cli=parser.parse_args()
    main(cli.output_dir,cli.include_english_major)
