"""Reproducible simulation and offline benchmark."""
import time
import numpy as np
from sklearn.model_selection import train_test_split
from sklearn.linear_model import LogisticRegression
from sklearn.tree import DecisionTreeClassifier
from sklearn.ensemble import RandomForestClassifier
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import make_pipeline
from sklearn.metrics import roc_auc_score, confusion_matrix

def simulate(seed, n=10000):
    rng = np.random.default_rng(seed)
    income = rng.lognormal(10.8, .45, n).round()
    amount = rng.integers(1000, 30001, n)
    load = rng.beta(2, 5, n)
    late = rng.poisson(.55, n)
    z = -3.4 + 3*load + .85*late + 1.6*amount/income
    return np.column_stack([income, amount, load, late]), rng.binomial(1, 1/(1+np.exp(-z)))

def benchmark(seed, threshold):
    x, y = simulate(seed)
    a,b,c,d = train_test_split(x,y,test_size=.25,stratify=y,random_state=seed)
    noisy = b.copy()
    noisy[:,0] *= np.random.default_rng(seed+1).uniform(.9,1.1,len(b))
    rows = []
    for name,model in [
        ('Логистическая регрессия',make_pipeline(StandardScaler(),LogisticRegression())),
        ('Дерево решений',DecisionTreeClassifier(max_depth=5,random_state=seed)),
        ('Случайный лес',RandomForestClassifier(n_estimators=60,max_depth=8,random_state=seed))]:
        start = time.perf_counter()
        model.fit(a,c)
        elapsed = (time.perf_counter()-start)*1000
        p = model.predict_proba(b)[:,1]
        decision = p>=threshold
        tn,fp,fn,tp = confusion_matrix(d,decision).ravel()
        reject,approve = fp/(tn+fp),fn/(fn+tp)
        flip = np.mean(decision != (model.predict_proba(noisy)[:,1]>=threshold))
        index = 100*(.4*reject+.4*approve+.2*flip)
        rows.append(dict(name=name,auc=round(float(roc_auc_score(d,p)),4),
            reject=round(100*float(reject),2),approve=round(100*float(approve),2),
            flip=round(100*float(flip),2),ms=round(elapsed,2),
            score=round(float(index),2),matrix=[int(v) for v in (tn,fp,fn,tp)]))
    return sorted(rows,key=lambda r:r['score'])
