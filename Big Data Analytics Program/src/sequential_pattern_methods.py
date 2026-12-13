"""Singleton-state PrefixSpan and calendar-aware support recounts.

Each semester has exactly one mutually exclusive composite state. This is the
singleton-itemset special case, not general intra-itemset (I-extension) mining.
All weights are learner frequencies; repeated occurrences count only once per learner.
"""
from collections import Counter,defaultdict


def compressed_sequences(sequences):
    counts=Counter(tuple(s) for s in sequences)
    ordered=sorted(counts)
    return ordered,[counts[s] for s in ordered]


def prefixspan(sequences,weights=None,min_support=1,max_length=None):
    sequences=[tuple(s) for s in sequences]
    weights=[1]*len(sequences) if weights is None else list(weights)
    if len(weights)!=len(sequences) or min_support<1 or any(w<=0 or int(w)!=w for w in weights):
        raise ValueError('Positive integer learner weights and support threshold required')
    max_length=max((len(s) for s in sequences),default=0) if max_length is None else max_length
    if max_length<0:
        raise ValueError('Nonnegative maximum length required')
    result={}
    def grow(prefix,projected):
        if len(prefix)>=max_length:
            return
        extensions=defaultdict(list)
        for sid,start in projected:
            seen=set()
            for j in range(start,len(sequences[sid])):
                token=sequences[sid][j]
                if token not in seen:
                    # Earliest endpoint leaves the longest suffix for unconstrained extension.
                    extensions[token].append((sid,j+1))
                    seen.add(token)
        for token,projection in sorted(extensions.items()):
            support=sum(weights[sid] for sid,_ in projection)
            if support>=min_support:
                pattern=prefix+(token,)
                result[pattern]=int(support)
                grow(pattern,projection)
    grow((),[(i,0) for i,s in enumerate(sequences) if s])
    return result


def contains_subsequence(sequence,pattern):
    j=0
    for token in sequence:
        if j<len(pattern) and token==pattern[j]:
            j+=1
    return j==len(pattern)


def contains_contiguous(sequence,pattern):
    sequence,pattern=tuple(sequence),tuple(pattern)
    return any(sequence[i:i+len(pattern)]==pattern for i in range(len(sequence)-len(pattern)+1))


def support_counts(sequences,pattern,weights=None):
    weights=[1]*len(sequences) if weights is None else weights
    free=contiguous=anchored=0
    for seq,w in zip(sequences,weights):
        free+=int(contains_subsequence(seq,pattern))*w
        contiguous+=int(contains_contiguous(seq,pattern))*w
        anchored+=int(tuple(seq[:len(pattern)])==tuple(pattern))*w
    return dict(support=int(free),contiguous_support=int(contiguous),anchored_support=int(anchored))


def closed_patterns(patterns):
    """Postfilter, not CloSpan pruning; global only if all feasible lengths were mined."""
    return {p:n for p,n in patterns.items() if not any(len(q)>len(p) and m==n and contains_subsequence(q,p)
                                                     for q,m in patterns.items())}
