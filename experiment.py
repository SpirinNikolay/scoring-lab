"""Reproducible simulation and offline benchmark."""
import time, tracemalloc
import numpy as np
from sklearn.model_selection import train_test_split
from sklearn.linear_model import LogisticRegression
from sklearn.tree import DecisionTreeClassifier
from sklearn.ensemble import RandomForestClassifier
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import make_pipeline
from sklearn.metrics import roc_auc_score, confusion_matrix, roc_curve

def simulate(seed, n=10000):
    rng = np.random.default_rng(seed)
    income = rng.lognormal(10.8, .45, n).round()
    amount = rng.integers(1000, 30001, n)
    load = rng.beta(2, 5, n)
    late = rng.poisson(.55, n)
    z = -3.4 + 3*load + .85*late + 1.6*amount/income
    return np.column_stack([income, amount, load, late]), rng.binomial(1, 1/(1+np.exp(-z)))

def benchmark(seed, threshold, records=None, depth=5, trees=60):
    if records is None:
        x,y=simulate(seed)
    else:
        data=np.asarray(records,dtype=float)
        x,y=data[:,:4],data[:,4].astype(int)
    train_x,b,train_y,d = train_test_split(x,y,test_size=.25,stratify=y,random_state=seed)
    noisy = b.copy()
    noisy[:,0] *= np.random.default_rng(seed+1).uniform(.9,1.1,len(b))
    rows = []
    for name,model in [
        ('Логистическая регрессия',make_pipeline(StandardScaler(),LogisticRegression())),
        ('Дерево решений',DecisionTreeClassifier(max_depth=depth,random_state=seed)),
        ('Случайный лес',RandomForestClassifier(n_estimators=trees,max_depth=8,random_state=seed))]:
        tracemalloc.start()
        start = time.perf_counter()
        try:
            model.fit(train_x,train_y)
        finally:
            peak=tracemalloc.get_traced_memory()[1]
            tracemalloc.stop()
        elapsed = (time.perf_counter()-start)*1000
        prediction_start=time.perf_counter()
        p = model.predict_proba(b)[:,1]
        prediction_ms=1000*(time.perf_counter()-prediction_start)
        decision = p>=threshold
        tn,fp,fn,tp = confusion_matrix(d,decision).ravel()
        reject,approve = fp/(tn+fp),fn/(fn+tp)
        shifted=model.predict_proba(noisy)[:,1]
        flip = np.mean(decision != (shifted>=threshold))
        scenarios=[]
        for t in sorted({max(1,round(threshold*100)-5),round(threshold*100),min(99,round(threshold*100)+5)}):
            decision_t=p>=t/100
            a=100*decision_t[d==0].mean()
            missed=100*(~decision_t[d==1]).mean()
            c=.4*a+.4*missed+20*np.mean(decision_t!=(shifted>=t/100))
            scenarios.append([t,round(float(a),2),round(float(missed),2),round(float(c),2)])
        index = 100*(.4*reject+.4*approve+.2*flip)
        fpr,tpr,_=roc_curve(d,p)
        points=' '.join(f'{100*u:.2f},{100*(1-v):.2f}' for u,v in zip(fpr,tpr))
        rows.append(dict(name=name,peak=round(peak/1048576,3),predict=round(prediction_ms,3),scenarios=scenarios,points=points,auc=round(float(roc_auc_score(d,p)),4),
            reject=round(100*float(reject),2),approve=round(100*float(approve),2),
            flip=round(100*float(flip),2),ms=round(elapsed,2),
            score=round(float(index),2),matrix=[int(v) for v in (tn,fp,fn,tp)]))
    return sorted(rows,key=lambda r:r['score'])




