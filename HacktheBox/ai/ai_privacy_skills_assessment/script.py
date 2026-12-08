import numpy as np, torch, torch.nn as nn, torch.nn.functional as F
import torchvision, torchvision.transforms as T
from torch.utils.data import DataLoader
from safetensors.torch import save_file

torch.manual_seed(0); np.random.seed(0)
DEV = "cuda" if torch.cuda.is_available() else "cpu"
EPOCHS, LR, WD, SMOOTH = 4, 1e-3, 5e-3, 0.1

norm = T.Normalize((0.2860,), (0.3530,))
base = T.Compose([T.ToTensor(), norm])
aug = T.Compose([T.RandomHorizontalFlip(), T.RandomCrop(28, padding=2), T.ToTensor(), norm])

train_aug = torchvision.datasets.FashionMNIST("./data", train=True, download=True, transform=aug)
train_plain = torchvision.datasets.FashionMNIST("./data", train=True, download=True, transform=base)
test_ds = torchvision.datasets.FashionMNIST("./data", train=False, download=True, transform=base)

tl = DataLoader(train_aug, batch_size=128, shuffle=True)
eval_tr = DataLoader(train_plain, batch_size=1000)
eval_te = DataLoader(test_ds, batch_size=1000)

class FashionMNISTCNN(nn.Module):
    def __init__(self):
        super().__init__()
        self.conv1 = nn.Conv2d(1, 32, kernel_size=3, padding=1)
        self.conv2 = nn.Conv2d(32, 64, kernel_size=3, padding=1)
        self.conv3 = nn.Conv2d(64, 64, kernel_size=3, padding=1)
        self.pool = nn.MaxPool2d(2, 2)
        self.relu = nn.ReLU()
        self.fc1 = nn.Linear(64 * 3 * 3, 128)
        self.fc2 = nn.Linear(128, 10)
    def forward(self, x):
        x = self.pool(self.relu(self.conv1(x)))
        x = self.pool(self.relu(self.conv2(x)))
        x = self.pool(self.relu(self.conv3(x)))
        x = x.view(-1, 64 * 3 * 3)
        x = self.relu(self.fc1(x))
        return self.fc2(x)

model = FashionMNISTCNN().to(DEV)
opt = torch.optim.AdamW(model.parameters(), lr=LR, weight_decay=WD)

@torch.no_grad()
def stats(loader):
    model.eval(); conf, correct = [], []
    for x, y in loader:
        p = F.softmax(model(x.to(DEV)), 1).cpu()
        conf.append(p.max(1).values); correct.append((p.argmax(1) == y).float())
    return torch.cat(conf).numpy(), torch.cat(correct).numpy()

def mia_estimate(c_in, c_out):
    n = min(len(c_in), len(c_out))
    a, b = np.random.choice(c_in, n, False), np.random.choice(c_out, n, False)
    best = 0.5
    for t in np.quantile(np.concatenate([a, b]), np.linspace(0.01, 0.99, 99)):
        best = max(best, 0.5 * ((a >= t).mean() + (b < t).mean()))
    return best - 0.5

for ep in range(EPOCHS):
    model.train()
    for x, y in tl:
        opt.zero_grad()
        F.cross_entropy(model(x.to(DEV)), y.to(DEV), label_smoothing=SMOOTH).backward()
        opt.step()
    c_tr, a_tr = stats(eval_tr); c_te, a_te = stats(eval_te)
    print(f"epoch {ep+1}: train acc {a_tr.mean():.4f} test acc {a_te.mean():.4f} "
          f"local MIA adv ~{mia_estimate(c_tr, c_te):.4f}")

save_file({k: v.cpu().contiguous() for k, v in model.state_dict().items()},
          "defended_model.safetensors")
