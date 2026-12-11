"""Documented CPU reimplementations of three DoH paper architectures.

STCR's unspecified channel width and kernel size are fixed at 32 and 3.
MTL uses the two available Layer-2 tasks. All transformations fit training rows.
The stack uses date-grouped out-of-fold predictions and fold-local selection.
"""

import numpy as np
import torch
from sklearn.ensemble import RandomForestClassifier
from sklearn.feature_selection import RFE, mutual_info_classif
from sklearn.impute import SimpleImputer
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.preprocessing import MinMaxScaler, StandardScaler
from torch import nn
from torch.nn import functional as F
from xgboost import XGBClassifier


torch.set_num_threads(2)
torch.set_num_interop_threads(1)
torch.use_deterministic_algorithms(True)


class FeatureTransform:
    def __init__(self, method, seed):
        self.method, self.seed = method, seed
        self.imputer = SimpleImputer(strategy="median", keep_empty_features=True)
        self.scaler = StandardScaler() if method == "stack" else MinMaxScaler(clip=True)

    def fit(self, x, y, tools=None):
        clean = self.imputer.fit_transform(x)
        self.selected = np.arange(clean.shape[1])
        self.attention = None
        if self.method == "stcr":
            # Duration is excluded by STCR, leaving 28 candidate statistics.
            importance = mutual_info_classif(clean[:, 1:], y, random_state=self.seed)
            self.selected = np.sort(np.argsort(importance, kind="stable")[-19:] + 1)
        elif self.method == "stack":
            estimator = XGBClassifier(n_estimators=100, max_depth=6, n_jobs=1,
                                      random_state=self.seed, eval_metric="logloss")
            selector = RFE(estimator, n_features_to_select=13, step=1).fit(clean, y)
            self.selected = np.flatnonzero(selector.support_)
        elif self.method == "mtl":
            detector = RandomForestClassifier(n_estimators=100, n_jobs=1, random_state=self.seed)
            subtype = RandomForestClassifier(n_estimators=100, n_jobs=1, random_state=self.seed)
            first = detector.fit(clean, y).feature_importances_
            mask = y == 1
            second = subtype.fit(clean[mask], tools[mask]).feature_importances_
            self.selected = np.sort(np.argsort(first + second, kind="stable")[-25:])
            self.attention = np.stack([first, second]).astype(np.float32)
        self.scaler.fit(clean[:, self.selected])
        return self

    def transform(self, x):
        result = self.scaler.transform(self.imputer.transform(x)[:, self.selected])
        if not np.isfinite(result).all():
            raise ValueError("Non-finite transformed model input.")
        return result.astype(np.float32)


class CausalBlock(nn.Module):
    def __init__(self, in_channels, channels, dilation):
        super().__init__()
        self.padding = 2 * dilation
        self.first = nn.Conv1d(in_channels, channels, 3, dilation=dilation)
        self.second = nn.Conv1d(channels, channels, 3, dilation=dilation)
        self.skip = nn.Conv1d(in_channels, channels, 1) if in_channels != channels else nn.Identity()
        self.dropout = nn.Dropout(0.05)

    def convolution(self, x, layer):
        # Lower dilated convolution to a dense multiply for short feature vectors.
        # The kernel order and zero-padding are identical to Conv1d.
        windows = F.pad(x, (self.padding, 0)).unfold(2, self.padding + 1, 1)
        windows = windows[..., ::layer.dilation[0]]
        windows = windows.permute(0, 2, 1, 3).reshape(x.shape[0], x.shape[2], -1)
        return F.linear(windows, layer.weight.flatten(1), layer.bias).transpose(1, 2)

    def forward(self, x):
        z = self.dropout(F.relu(self.convolution(x, self.first)))
        z = self.dropout(F.relu(self.convolution(z, self.second)))
        return F.relu(z + self.skip(x))


class STCR(nn.Module):
    def __init__(self, modulation=True, attention=True):
        super().__init__()
        self.use_modulation, self.use_attention = modulation, attention
        self.scale = nn.Parameter(torch.ones(1))
        self.shift = nn.Parameter(torch.zeros(1))
        self.blocks = nn.Sequential(*[CausalBlock(1 if i == 0 else 32, 32, 2**i) for i in range(7)])
        self.qkv = nn.Linear(32, 96)
        self.out = nn.Linear(32, 32)
        self.classifier = nn.Linear(32, 1)

    def forward(self, x):
        x = x.unsqueeze(1)
        if self.use_modulation:
            x = self.scale * x + self.shift
        z = self.blocks(x).transpose(1, 2)
        if self.use_attention:
            batch, length, _ = z.shape
            qkv = self.qkv(z).reshape(batch, length, 3, 4, 8).permute(2, 0, 3, 1, 4)
            query, key, value = qkv.unbind(0)
            weights = torch.softmax(F.relu(query) @ F.relu(key).transpose(-2, -1) / np.sqrt(8), dim=-1)
            z = self.out((weights @ value).transpose(1, 2).reshape(batch, length, 32))
        return self.classifier(z.mean(dim=1)).squeeze(1)


class RecurrentBase(nn.Module):
    def __init__(self, features, kind, hidden):
        super().__init__()
        recurrent = nn.GRU if kind == "GRU" else nn.LSTM
        self.recurrent = recurrent(features, hidden, batch_first=True)
        self.dense = nn.Sequential(nn.Linear(hidden, 32), nn.ReLU(), nn.Linear(32, 1))

    def forward(self, x):
        sequence, _ = self.recurrent(x.unsqueeze(1))
        return self.dense(sequence[:, -1]).squeeze(1)


class MultiTaskCNN(nn.Module):
    def __init__(self, attention):
        super().__init__()
        self.encoder = nn.Sequential(nn.Conv2d(1, 32, 3, padding=1), nn.ReLU(), nn.MaxPool2d(2),
                                     nn.Conv2d(32, 64, 3, padding=1), nn.ReLU(),
                                     nn.Conv2d(64, 128, 3, padding=1), nn.ReLU(), nn.AdaptiveAvgPool2d(1))
        self.shared = nn.Linear(128, 64)
        self.dropout = nn.Dropout(0.3)
        self.head_features = nn.ModuleList([nn.Linear(64, 29), nn.Linear(64, 29)])
        self.outputs = nn.ModuleList([nn.Linear(29, 1), nn.Linear(29, 3)])
        self.register_buffer("attention", torch.tensor(attention))

    def forward(self, x):
        hidden = self.encoder(x.reshape(-1, 1, 5, 5)).flatten(1)
        shared = self.dropout(F.relu(self.shared(hidden)))
        heads = [self.outputs[i](F.relu(layer(shared)) * self.attention[i])
                 for i, layer in enumerate(self.head_features)]
        return heads[0].squeeze(1), heads[1]


def train_network(model, x, y, epochs, batch_size, seed, focal=False, tools=None):
    x_tensor = torch.from_numpy(x)
    y_tensor = torch.tensor(y, dtype=torch.float32)
    tool_tensor = torch.tensor(tools, dtype=torch.long) if tools is not None else None
    optimizer = torch.optim.Adam(model.parameters(), lr=0.001)
    weights = nn.Parameter(torch.ones(2))
    weight_optimizer = torch.optim.Adam([weights], lr=0.001)
    initial_losses = None
    generator = torch.Generator().manual_seed(seed)
    history = []
    step = 0
    for epoch in range(epochs):
        model.train()
        total = 0.0
        for indices in torch.randperm(len(x), generator=generator).split(batch_size):
            target = y_tensor[indices]
            optimizer.zero_grad()
            output = model(x_tensor[indices])
            if tools is not None:
                binary, classes = output
                active = target == 1
                if not active.any():
                    raise RuntimeError("A multitask batch needs at least one tunnel example.")
                losses = torch.stack([F.binary_cross_entropy_with_logits(binary, target),
                                      F.cross_entropy(classes[active], tool_tensor[indices][active])])
                if initial_losses is None:
                    initial_losses = losses.detach().clamp_min(1e-8)
                # GradNorm updates task weights using the final shared dense layer.
                if step % 10 == 0:
                    base_norms = torch.stack([torch.autograd.grad(loss, model.shared.weight,
                                              retain_graph=True)[0].norm().detach() for loss in losses])
                    weighted_norms = weights * base_norms
                    rates = losses.detach() / initial_losses
                    targets = weighted_norms.mean().detach() * (rates / rates.mean()).pow(1.5)
                    grad_loss = (weighted_norms - targets).abs().sum()
                    weight_optimizer.zero_grad()
                    grad_loss.backward()
                    weight_optimizer.step()
                    with torch.no_grad():
                        weights.clamp_(min=0.01)
                        weights.mul_(2 / weights.sum())
                loss = (weights.detach() * losses).sum()
            else:
                loss_values = F.binary_cross_entropy_with_logits(output, target, reduction="none")
                if focal:
                    probability_correct = torch.exp(-loss_values)
                    alpha = torch.where(target == 1, 0.25, 0.75)
                    loss_values = alpha * (1 - probability_correct).pow(2) * loss_values
                loss = loss_values.mean()
            if not torch.isfinite(loss):
                raise RuntimeError("Training loss became non-finite.")
            loss.backward()
            optimizer.step()
            total += float(loss.detach()) * len(indices)
            step += 1
        history.append(total / len(x))
    return history


def predict_network(model, x):
    model.eval()
    scores = []
    with torch.no_grad():
        for batch in torch.from_numpy(x).split(2048):
            output = model(batch)
            if isinstance(output, tuple):
                output = output[0]
            scores.append(torch.sigmoid(output).numpy())
    result = np.concatenate(scores)
    if not np.isfinite(result).all():
        raise RuntimeError("Non-finite predictions.")
    return result


class NeuralDetector:
    def __init__(self, name, seed=73, epochs=50):
        self.name, self.seed, self.epochs = name, seed, epochs

    def fit(self, x, y, groups=None, tools=None):
        torch.manual_seed(self.seed)
        method = "mtl" if self.name.startswith("MTL") else "stcr"
        self.transformer = FeatureTransform(method, self.seed).fit(x, y, tools)
        self.model = MultiTaskCNN(self.transformer.attention) if method == "mtl" else STCR(
            modulation=self.name != "STCR_no_modulation", attention=self.name != "STCR_no_attention")
        self.history = train_network(self.model, self.transformer.transform(x), y, self.epochs, 128,
                                     self.seed, focal=method == "stcr", tools=tools if method == "mtl" else None)
        return self

    def predict(self, x):
        return predict_network(self.model, self.transformer.transform(x))


class StackedDetector:
    def __init__(self, seed=73, epochs=10):
        self.seed, self.epochs = seed, epochs
        self.kinds = [("GRU", 32), ("LSTM", 32), ("GRU", 64), ("LSTM", 64)]

    def fit(self, x, y, groups, tools=None):
        out_of_fold = np.full((len(x), 4), np.nan)
        splitter = StratifiedGroupKFold(5, shuffle=True, random_state=self.seed)
        for fold, (fit, held) in enumerate(splitter.split(x, y, groups)):
            if set(groups[fit]) & set(groups[held]) or len(np.unique(y[fit])) < 2:
                raise RuntimeError("Invalid grouped stacking fold.")
            transformer = FeatureTransform("stack", self.seed).fit(x[fit], y[fit])
            x_fit, x_held = transformer.transform(x[fit]), transformer.transform(x[held])
            for column, (kind, hidden) in enumerate(self.kinds):
                seed = self.seed + 10 * fold + column
                torch.manual_seed(seed)
                model = RecurrentBase(x_fit.shape[1], kind, hidden)
                train_network(model, x_fit, y[fit], self.epochs, 64, seed)
                out_of_fold[held, column] = predict_network(model, x_held)
        if not np.isfinite(out_of_fold).all():
            raise RuntimeError("Incomplete out-of-fold scores.")
        self.meta = XGBClassifier(n_estimators=300, learning_rate=0.05, max_depth=3,
                                  eval_metric="logloss", random_state=self.seed, n_jobs=1)
        self.meta.fit(out_of_fold, y)
        self.transformer = FeatureTransform("stack", self.seed).fit(x, y)
        transformed = self.transformer.transform(x)
        self.models, self.history = [], []
        for column, (kind, hidden) in enumerate(self.kinds):
            seed = self.seed + 100 + column
            torch.manual_seed(seed)
            model = RecurrentBase(transformed.shape[1], kind, hidden)
            history = train_network(model, transformed, y, self.epochs, 64, seed)
            self.models.append(model)
            self.history.append(history)
        return self

    def predict(self, x):
        transformed = self.transformer.transform(x)
        meta_features = np.column_stack([predict_network(model, transformed) for model in self.models])
        return self.meta.predict_proba(meta_features)[:, 1]
