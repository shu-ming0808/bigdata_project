"""Frequency-weighted PAM on observed unique sequences, retaining learner multiplicity."""
import numpy as np


def hamming(sequences):
    a=np.asarray([list(x) for x in sequences])
    if len({len(x) for x in sequences})!=1:raise ValueError('Equal sequence lengths required')
    return (a[:,None,:]!=a[None,:,:]).sum(axis=2).astype(float)


def weighted_pam(d,w,k,max_swaps=100):
    """PAM BUILD then best-improving SWAP; no claim of a global optimum."""
    w=np.asarray(w,float);d=np.asarray(d,float)
    if not (0<k<len(w)) or np.any(w<=0):raise ValueError('Positive weights and 1<=k<m required')
    medoids=[int(np.argmin(w@d))]
    while len(medoids)<k:
        nearest=d[:,medoids].min(axis=1)
        costs=(w[:,None]*np.minimum(nearest[:,None],d)).sum(axis=0)
        costs[medoids]=np.inf;medoids.append(int(costs.argmin()))
    converged=False
    for iteration in range(max_swaps):
        current=float(w@d[:,medoids].min(axis=1));best=current;swap=None
        candidates=[x for x in range(len(w)) if x not in medoids]
        for slot in range(k):
            rest=[v for j,v in enumerate(medoids) if j!=slot]
            without=d[:,rest].min(axis=1) if rest else np.full(len(w),np.inf)
            costs=(w[:,None]*np.minimum(without[:,None],d[:,candidates])).sum(axis=0)
            pos=int(costs.argmin())
            if costs[pos]<best-1e-9:best=float(costs[pos]);swap=(slot,candidates[pos])
        if swap is None:converged=True;break
        medoids[swap[0]]=swap[1]
    if not converged:raise RuntimeError('PAM swap limit reached')
    labels=d[:,medoids].argmin(axis=1)
    if len(np.unique(labels))!=k:raise RuntimeError('Empty PAM cluster')
    return np.asarray(medoids),labels,float(w@d[:,medoids].min(axis=1))


def weighted_silhouette(d,w,labels):
    """Equivalent to learner-level silhouette when repeated sequences have distance zero."""
    w=np.asarray(w,float);labels=np.asarray(labels);scores=np.zeros(len(w))
    for i in range(len(w)):
        own=labels==labels[i];total=w[own].sum()
        if total<=1:continue
        a=float(d[i,own]@w[own]/(total-1))
        b=min(float(d[i,labels==other]@w[labels==other]/w[labels==other].sum()) for other in np.unique(labels) if other!=labels[i])
        scores[i]=(b-a)/max(a,b) if max(a,b)>0 else 0.
    return float(w@scores/w.sum())


def run_count(pattern):
    return sum(x=='1' and (i==0 or pattern[i-1]!='1') for i,x in enumerate(pattern))
