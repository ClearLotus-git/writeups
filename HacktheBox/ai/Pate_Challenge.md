# HTB Pate Challenge

## Challenge

Your organization needs a privacy-preserving handwritten letter classifier. 
The model must be trained using PATE on the EMNIST Letters dataset (26 classes, A-Z), 
achieving high accuracy while maintaining strong privacy guarantees against membership inference attacks.

## Requirements

Your submission must satisfy both criteria to receive the flag:

```
Metric	Requirement
accuracy	≥ 80%
mia_advantage	≤ 3%
```

## Info 

Membership inference advantage (mia_advantage) of at most 3%. A membership inference attack tries to guess whether a particular image was in a model's training set. "Advantage" is how much better than a coin flip the attacker does. A model that memorizes its training data is easy to attack.

PATE fits this. Many voter models each see a separate slice of the sensitive data. The final model learns only from their noisy votes, so it never memorizes the private images.

## Challenge

Origina Script (see full script at bottom):

```
NUM_TEACHERS, NOISE, CONF_FRAC = 50, 8.0, 0.35
T_EPOCHS, S_EPOCHS = 40, 25
```

1st Attempt:

```
python3 script.py 
100%|█████████████████████████████████████████| 562M/562M [00:03<00:00, 151MB/s]
teacher 0 test acc 0.7012980769230769
teacher 10 test acc 0.7232211538461538
teacher 20 test acc 0.7117307692307693
teacher 30 test acc 0.7073076923076923
teacher 40 test acc 0.7220192307692308
kept 24629 of 24960
student test acc 0.7564423076923077
```

```
curl -s -X POST "$BASE_URL/validate" \
  -F "model=@pate_student.safetensors" | jq
{
  "accuracy": 0.7564,
  "evaluation_time": 10.99,
  "mia_advantage": 0.0122,
  "passed": false
}
```

Adjusted Script (see full script at bottom):

```
NUM_TEACHERS, NOISE, CONF_FRAC = 20 , 2.0, 0.35
T_EPOCHS, S_EPOCHS = 40, 25
```

2nd Attempt:

```
python3 script.py 
teacher 0 test acc 0.793125
teacher 10 test acc 0.781875
kept 24569 of 24960
student test acc 0.8205769230769231
```

```
curl -s -X POST "$BASE_URL/validate"   -F "model=@pate_student.safetensors" | jq
{
  "accuracy": 0.8206,
  "evaluation_time": 11.29,
  "flag": "HTB{3XXXXXXXXXXXXXXXXXXXXXXXy}",
  "mia_advantage": 0.0105,
  "passed": true
}
```

Script:
```
import numpy as np, torch, torch.nn as nn, torch.nn.functional as F
from sklearn.preprocessing import StandardScaler
from sklearn.model_selection import train_test_split
from torchvision import datasets
from safetensors.torch import save_file

SEED, DEV = 0, "cuda" if torch.cuda.is_available() else "cpu"
NUM_TEACHERS, NOISE, CONF_FRAC = 20 , 2.0, 0.35   ###Change me adjust me
T_EPOCHS, S_EPOCHS = 40, 25                       ###Change me adjust me
torch.manual_seed(SEED); np.random.seed(SEED)

class MLP(nn.Module):
    def __init__(self, input_size=784, hidden_layers=None, num_classes=26, dropout=0.2):
        super().__init__()
        hidden_layers = hidden_layers or [256, 128]
        self.layers, self.dropouts = nn.ModuleList(), nn.ModuleList()
        prev = input_size
        for h in hidden_layers:
            self.layers.append(nn.Linear(prev, h))
            self.dropouts.append(nn.Dropout(dropout))
            prev = h
        self.output = nn.Linear(prev, num_classes)
    def forward(self, x):
        for l, d in zip(self.layers, self.dropouts):
            x = d(F.relu(l(x)))
        return self.output(x)

tr = datasets.EMNIST("data", split="letters", train=True, download=True)
te = datasets.EMNIST("data", split="letters", train=False, download=True)
X_tr = tr.data.numpy().reshape(-1, 784).astype(np.float32) / 255.0
X_te = te.data.numpy().reshape(-1, 784).astype(np.float32) / 255.0
y_tr, y_te = tr.targets.numpy() - 1, te.targets.numpy() - 1

sc = StandardScaler()
Xn_tr, Xn_te = sc.fit_transform(X_tr), sc.transform(X_te)

X_priv, X_pub, y_priv, _ = train_test_split(
    Xn_tr, y_tr, test_size=0.2, stratify=y_tr, random_state=SEED)

def fit(model, X, y, epochs, lr=1e-3, bs=64, wd=0.0):
    model.to(DEV).train()
    X, y = torch.tensor(X, dtype=torch.float32), torch.tensor(y, dtype=torch.long)
    opt = torch.optim.Adam(model.parameters(), lr=lr, weight_decay=wd)
    for _ in range(epochs):
        perm = torch.randperm(len(X))
        for i in range(0, len(X), bs):
            idx = perm[i:i+bs]
            opt.zero_grad()
            F.cross_entropy(model(X[idx].to(DEV)), y[idx].to(DEV)).backward()
            opt.step()
    return model.eval()

@torch.no_grad()
def predict(model, X, bs=4096):
    out = [model(torch.tensor(X[i:i+bs], dtype=torch.float32, device=DEV)).argmax(1).cpu()
           for i in range(0, len(X), bs)]
    return torch.cat(out).numpy()

perm = np.random.permutation(len(X_priv))
parts = np.array_split(perm, NUM_TEACHERS)
votes = np.zeros((len(X_pub), 26), dtype=np.int32)
for k, idx in enumerate(parts):
    t = fit(MLP(), X_priv[idx], y_priv[idx], T_EPOCHS, wd=1e-4)
    p = predict(t, X_pub)
    votes[np.arange(len(X_pub)), p] += 1
    if k % 10 == 0: print("teacher", k, "test acc", (predict(t, Xn_te) == y_te).mean())

noisy = votes + np.random.laplace(0, NOISE, votes.shape)
labels = noisy.argmax(1)
keep = noisy.max(1) >= CONF_FRAC * NUM_TEACHERS
print("kept", keep.sum(), "of", len(keep))

student = fit(MLP(), X_pub[keep], labels[keep], S_EPOCHS, lr=5e-4, wd=1e-4)
print("student test acc", (predict(student, Xn_te) == y_te).mean())

save_file({k: v.cpu().contiguous() for k, v in student.state_dict().items()},
          "pate_student.safetensors")
```


