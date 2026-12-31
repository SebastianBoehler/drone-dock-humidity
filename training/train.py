"""Fit the training split, select cutoffs on validation and evaluate held-out events."""

import csv
import json

import numpy as np
from collect import DATA, EVAL, FEATURES, MODEL
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler


def balanced(y, pred):
    return (pred[y].mean() + 1 - pred[~y].mean()) / 2


def select(y, score):
    values = np.unique(score)
    cuts = np.r_[values[0], (values[1:] + values[:-1]) / 2, np.nextafter(values[-1], np.inf)]
    return max((balanced(y, score >= cut), cut) for cut in cuts)


def fit(x, y, train):
    # All rules and models must decide using the same first three event readings.
    # On the DHT22 grid a six-reading median can include half a tenth.
    # Keep identical rule scores tied when selecting validation cutoffs.
    excess = x[:, 1]
    trend = excess + x[:, 2]
    excess = np.rint(excess * 20) / 20
    trend = np.rint(trend * 20) / 20
    scores = {'absolute': x[:, 0], 'excess': excess, 'trend': trend}
    models = {}
    for name, cols in [('logistic_two', [1, 2]), ('logistic_five', [0, 1, 2, 3, 4])]:
        z = x[:, cols]
        pipeline = make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000))
        pipeline.fit(z[train], y[train])
        scaler, classifier = pipeline.steps[0][1], pipeline.steps[1][1]
        weights = classifier.coef_[0] / scaler.scale_
        bias = classifier.intercept_[0] - weights @ scaler.mean_
        scores[name] = z @ weights + bias
        np.testing.assert_allclose(scores[name], pipeline.decision_function(z), atol=1e-10)
        models[name] = {
            'inputs': [FEATURES[c] for c in cols],
            'weights': weights.tolist(),
            'bias': bias,
        }
    return scores, models


def run():
    with (DATA / 'events.csv').open() as stream:
        rows = list(csv.DictReader(stream))
    x = np.array([[float(r[k]) for k in FEATURES] for r in rows])
    y = np.array([r['persistent'] == '1' for r in rows])
    split = np.array([r['split'] for r in rows])
    train, valid, test = [split == k for k in ('train', 'valid', 'test')]
    for part in ('train', 'valid', 'test'):
        print(part, sum(split == part), 'persistent', y[split == part].sum())
    scores, models = fit(x, y, train)
    settings = {k: select(y[valid], score[valid]) for k, score in scores.items()}
    predictions = {k: score >= settings[k][1] for k, score in scores.items()}
    metrics = []
    for name, pred in predictions.items():
        val, cut = settings[name]
        if name in models:
            models[name]['decision_logit'] = cut
        fp = int(sum(test & pred & ~y))
        fn = int(sum(test & ~pred & y))
        metrics.append(
            [
                'test',
                name,
                cut,
                val,
                balanced(y[test], pred[test]),
                np.mean(y[test] == pred[test]),
                fp,
                fn,
            ]
        )
        print(name, np.round(metrics[-1][2:], 4))
    with (EVAL / 'metrics.csv').open('w', newline='') as stream:
        writer = csv.writer(stream)
        writer.writerow(
            [
                'split',
                'method',
                'cut',
                'validation_ba',
                'test_ba',
                'test_accuracy',
                'false_alarms',
                'misses',
            ]
        )
        writer.writerows(metrics)
    with (EVAL / 'predictions.csv').open('w', newline='') as stream:
        writer = csv.writer(stream)
        writer.writerow(['id', 'split', 'persistent', *predictions])
        for i in np.flatnonzero(test):
            writer.writerow(
                [rows[i]['id'], split[i], int(y[i]), *(int(p[i]) for p in predictions.values())]
            )
    export = {
        'training_source': 'doi:10.5281/zenodo.15130001, DHT22 on the minute, 2-5 Sep 2024',
        'trend_cut': settings['trend'][1],
        'rule': 'dot(inputs, weights) + bias >= decision_logit',
        'models': models,
    }
    MODEL.parent.mkdir(exist_ok=True)
    MODEL.write_text(json.dumps(export, indent=2) + '\n')


if __name__ == '__main__':
    run()
