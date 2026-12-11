"""TGM paper-guided implementation and explicitly named sequence baselines.

TGM uses Table 3 (four encoder layers, not the conflicting two-layer algorithm).
The paper does not fully specify embedding alignment, attention width, sequence
normalization or feed-forward width; our choices are recorded in CONFIG.
AdaPublic is a public-description prototype, NOT a full AdaDoHTool reproduction.
Its substitute neighbor loss and hyperparameters are local design choices.
"""
import copy
import math
import numpy as np
import torch
from torch import nn
from torch.nn import functional as F
from sklearn.metrics import f1_score
from sklearn.preprocessing import StandardScaler

torch.set_num_threads(2)
torch.use_deterministic_algorithms(True)

CONFIG = {'tgm': {'sequence_length':16, 'transformer_layers':4, 'embedding':64, 'heads':4,
    'feed_forward':256,'gru_layers':2,'gru_hidden':128,'statistical_hidden':64,
    'fusion':'project GRU to 64; additive attention over three 64D branches',
    'dropout':.5,'batch_size':256,'epochs_max':100,'patience':10,'adam_lr':.001,
    'label_smoothing':.1,'selection':'validation macro F1; earliest checkpoint on ties',
    'length_scaling':'IP total length / 1500','time_scaling':'log1p seconds, training z-score',
    'statistics_scaling':'training z-score'},
    'ada_public':{'status':'public-description-inspired prototype, NOT full paper replication',
    'input':'client-to-server TLS outer application-record lengths, first 32, zero padded',
    'embedding_dim':64,'embedding':'supervised learned embedding, not verified original word2vec',
    'kernels':[3,4,5],'channels':64,'feature_dim':128,'dropout':.5,'epochs_max':100,
    'batch_size':256,'patience':10,'adam_lr':.001,'neighbor_loss':'batch supervised soft-neighbor NLL',
    'neighbor_loss_weight':.1,'neighbor_temperature':.1,'knn_k':5,'knn_temperature':.1,
    'memory_capacity':1024,'update_confidence':.9,'update_order':'predict before optional insertion',
    'replacement':'FIFO','backbone_updates_at_test':False}}


class TransformerBranch(nn.Module):
    def __init__(self, length):
        super().__init__()
        self.projection = nn.Linear(2,64)
        layer = nn.TransformerEncoderLayer(64,4,256,.5,batch_first=True)
        self.encoder = nn.TransformerEncoder(layer,4,enable_nested_tensor=False)
        pos = torch.arange(length).float().unsqueeze(1)
        div = torch.exp(torch.arange(0,64,2).float()*(-math.log(10000)/64))
        pe = torch.zeros(length,64); pe[:,0::2]=torch.sin(pos*div); pe[:,1::2]=torch.cos(pos*div)
        self.register_buffer('pe',pe)
    def forward(self, x, n):
        mask = torch.arange(x.shape[1])[None,:] >= n[:,None]
        z = self.encoder(self.projection(x)+self.pe,src_key_padding_mask=mask)
        return (z*(~mask).unsqueeze(-1)).sum(1)/n[:,None].clamp_min(1)


class TGM(nn.Module):
    def __init__(self,length=16,ablation=None):
        super().__init__();self.ablation=ablation
        self.transformer=TransformerBranch(length)
        self.gru=nn.GRU(1,128,2,batch_first=True,dropout=.5)
        self.gru_projection=nn.Linear(128,64)
        self.mlp=nn.Sequential(nn.Linear(8,64),nn.ReLU(),nn.Dropout(.5),nn.Linear(64,64),nn.ReLU())
        self.attention=nn.Sequential(nn.Linear(64,64),nn.Tanh(),nn.Linear(64,1,bias=False))
        self.output=nn.Sequential(nn.Linear(64,64),nn.ReLU(),nn.Dropout(.5),nn.Linear(64,3))
    def forward(self,x):
        spatial,temporal,stats,n,tls=x
        sequence,_=self.gru(temporal)
        temporal_feature=self.gru_projection(sequence[torch.arange(len(n)),n-1])
        features=[self.transformer(spatial,n),temporal_feature,self.mlp(stats)]
        active=[i for i in range(3) if i != {'no_spatial':0,'no_temporal':1,'no_stats':2}.get(self.ablation,-1)]
        z=torch.stack([features[i] for i in active],1)
        if self.ablation=='no_attention':
            fused=z.mean(1)
        else:
            weights=torch.softmax(self.attention(z),1)
            fused=(z*weights).sum(1)
        return self.output(fused)


class SequenceBaseline(nn.Module):
    def __init__(self,kind):
        super().__init__();self.kind=kind
        if kind=='CNN':
            self.encoder=nn.Sequential(nn.Conv1d(3,64,3,padding=1),nn.ReLU(),nn.Dropout(.5),
                                       nn.Conv1d(64,64,3,padding=1),nn.ReLU(),nn.AdaptiveMaxPool1d(1))
            self.output=nn.Linear(64,3)
        elif kind=='GRU':
            self.encoder=nn.GRU(3,128,2,batch_first=True,dropout=.5)
            self.output=nn.Linear(128,3)
        else:
            self.encoder=nn.Sequential(nn.Linear(8,64),nn.ReLU(),nn.Dropout(.5),nn.Linear(64,64),nn.ReLU())
            self.output=nn.Linear(64,3)
    def forward(self,x):
        spatial,temporal,stats,n,tls=x
        sequence=torch.cat([spatial,temporal],-1)
        if self.kind=='CNN': z=self.encoder(sequence.transpose(1,2)).squeeze(-1)
        elif self.kind=='GRU':
            z,_=self.encoder(sequence);z=z[torch.arange(len(n)),n-1]
        else: z=self.encoder(stats)
        return self.output(z)


class AdaPublic(nn.Module):
    def __init__(self):
        super().__init__()
        self.embedding=nn.Embedding(18434,64,padding_idx=0)
        self.conv=nn.ModuleList([nn.Conv1d(64,64,k) for k in (3,4,5)])
        self.dense=nn.Sequential(nn.Dropout(.5),nn.Linear(192,128),nn.ReLU())
        self.output=nn.Linear(128,3)
    def features(self,x):
        z=self.embedding(x[-1]).transpose(1,2)
        z=torch.cat([F.relu(conv(z)).amax(-1) for conv in self.conv],1)
        return F.normalize(self.dense(z),dim=-1)
    def forward(self,x): return self.output(self.features(x))


def neighbor_loss(z,y):
    sim=z@z.T/.1
    diagonal=torch.eye(len(z),dtype=torch.bool)
    positive=(y[:,None]==y[None,:]) & ~diagonal
    valid=positive.any(1)
    if not valid.any():return z.sum()*0
    denom=torch.logsumexp(sim.masked_fill(diagonal,-torch.inf),1)
    numer=torch.logsumexp(sim.masked_fill(~positive,-torch.inf),1)
    return (denom[valid]-numer[valid]).mean()


def transform(data,train,length):
    spatial=data['spatial'][:,:length].astype(np.float32).copy();spatial[:,:,0]/=1500
    temporal=np.log1p(data['temporal'][:,:length]).astype(np.float32)
    n=np.minimum(data['lengths'],length).astype(np.int64)
    mask=np.arange(length)[None,:]<n[:,None]
    selected=temporal[train][mask[train]]
    center=float(selected.mean());scale=max(float(selected.std()),1e-6)
    temporal=(temporal-center)/scale;temporal[~mask]=0
    scaler=StandardScaler().fit(data['stats'][train]);stats=scaler.transform(data['stats']).astype(np.float32)
    values=(spatial,temporal,stats,n,data['tls'][:,0].astype(np.int64))
    return tuple(torch.from_numpy(v) for v in values), {'time_mean':center,'time_std':scale,
           'stats_mean':scaler.mean_.tolist(),'stats_scale':scaler.scale_.tolist()}


def predict(model,x,ids,features=False):
    model.eval();out=[]
    with torch.no_grad():
        for batch in torch.as_tensor(ids).split(256):
            inputs=tuple(v[batch] for v in x)
            value=model.features(inputs) if features else torch.softmax(model(inputs),-1)
            out.append(value.numpy())
    return np.concatenate(out)


def fit(name,data,train,val,seed,length=16):
    torch.manual_seed(seed);np.random.seed(seed)
    x,scaling=transform(data,train,length)
    if name.startswith('TGM'):
        ablation=name.split(':',1)[1] if ':' in name else None
        model=TGM(length,ablation)
    elif name=='AdaPublic':model=AdaPublic()
    else:model=SequenceBaseline(name)
    opt=torch.optim.Adam(model.parameters(),lr=.001)
    generator=torch.Generator().manual_seed(seed);target=torch.tensor(data['y'],dtype=torch.long)
    best=-1.;checkpoint=None;stale=0;history=[]
    for epoch in range(100):
        model.train();total=0.
        for batch in torch.as_tensor(train)[torch.randperm(len(train),generator=generator)].split(256):
            inputs=tuple(v[batch] for v in x);y=target[batch];opt.zero_grad()
            if name=='AdaPublic':
                z=model.features(inputs);loss=F.cross_entropy(model.output(z),y)+.1*neighbor_loss(z,y)
            else:loss=F.cross_entropy(model(inputs),y,label_smoothing=.1 if name.startswith('TGM') else 0.)
            if not torch.isfinite(loss):raise ValueError('nonfinite loss')
            loss.backward();opt.step();total+=float(loss.detach())*len(batch)
        probs=predict(model,x,val);f1=f1_score(data['y'][val],probs.argmax(1),average='macro',labels=[0,1,2],zero_division=0)
        history.append({'epoch':epoch+1,'loss':total/len(train),'validation_macro_f1':f1})
        if f1>best+1e-8:
            best=f1;checkpoint=copy.deepcopy(model.state_dict());stale=0
        else:stale+=1
        if stale>=10:break
    model.load_state_dict(checkpoint)
    return model,x,{'history':history,'selected_epoch':max(range(len(history)),key=lambda i:history[i]['validation_macro_f1'])+1,
                    'scaling':scaling,'parameters':sum(p.numel() for p in model.parameters())}


def online_knn(source_z,source_y,test_z,*,mode='frozen',support_z=None,support_y=None,capacity=1024,confidence=.9):
    # There are no scored test labels in this API. Each example is predicted
    # before its own feature/pseudo-label can enter the FIFO memory.
    bank=[v.copy() for v in source_z];labels=list(map(int,source_y))
    if support_z is not None:
        bank.extend(v.copy() for v in support_z);labels.extend(map(int,support_y))
    bank,labels=bank[-capacity:],labels[-capacity:]
    predictions=[];inserted=[]
    for z in test_z:
        similarity=np.asarray(bank)@z
        nearest=np.argsort(-similarity,kind='stable')[:5]
        weights=np.exp((similarity[nearest]-similarity[nearest].max())/.1)
        p=np.bincount(np.asarray(labels)[nearest],weights=weights,minlength=3);p=p/p.sum()
        predictions.append(p)
        add=mode=='online' and p.max()>=confidence
        inserted.append(add)
        if add:
            bank.append(z.copy());labels.append(int(p.argmax()))
            if len(bank)>capacity:bank.pop(0);labels.pop(0)
    return np.asarray(predictions),np.asarray(inserted)
