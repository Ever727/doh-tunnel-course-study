"""Train all models on identical complete-session partitions; save predictions."""
import argparse
import hashlib
import json
from pathlib import Path
from time import perf_counter

import numpy as np
import pandas as pd
import torch  # Load before XGBoost on the ARM64 test environment.
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score,confusion_matrix,f1_score
from sklearn.model_selection import train_test_split
from xgboost import XGBClassifier
from sequence_models import CONFIG,fit,predict,online_knn


def metrics(y,probabilities):
    prediction=probabilities.argmax(1)
    cm=confusion_matrix(y,prediction,labels=[0,1,2])
    return {'accuracy':float(accuracy_score(y,prediction)),
            'macro_f1':float(f1_score(y,prediction,average='macro',labels=[0,1,2],zero_division=0)),
            'weighted_f1':float(f1_score(y,prediction,average='weighted',labels=[0,1,2],zero_division=0)),
            'per_class_recall':np.divide(cm.diagonal(),cm.sum(1),out=np.zeros(3),where=cm.sum(1)!=0).tolist(),
            'confusion_matrix':cm.tolist()}


def partitions(metadata,protocol):
    ids=np.arange(len(metadata));y=metadata.label.to_numpy()
    if protocol=='chronological':
        # Captures have long recording gaps despite the '48h' names. Use the
        # chronological 60% and 80% connection boundaries separately per tool.
        # A 60-second gap on both sides and exclusion of crossing connections
        # prevents a long session from leaking across a temporal boundary.
        parts=[[],[],[]]
        for _,group in metadata.groupby('tool'):
            group=group.sort_values(['start','session_id'])
            boundary1=group.start.iloc[int(.6*len(group))]
            boundary2=group.start.iloc[int(.8*len(group))]
            parts[0].extend(group.index[group.end < boundary1-60])
            parts[1].extend(group.index[(group.start >= boundary1+60)&(group.end < boundary2-60)])
            parts[2].extend(group.index[group.start >= boundary2+60])
        train,val,test=(np.asarray(v,dtype=int) for v in parts)
    else:
        develop,test=train_test_split(ids,test_size=.2,stratify=y,random_state=20261201)
        train,val=train_test_split(develop,test_size=.25,stratify=y[develop],random_state=20261201)
    for part in (train,val,test):
        if np.bincount(y[part],minlength=3).min()<5:raise ValueError('Too few sessions per class')
    assert not(set(train)&set(val) or set(train)&set(test) or set(val)&set(test))
    for a,b in ((train,val),(train,test),(val,test)):
        assert not set(metadata.fingerprint.iloc[a])&set(metadata.fingerprint.iloc[b])
    return train,val,test


def main():
    p=argparse.ArgumentParser()
    p.add_argument('data',type=Path);p.add_argument('output',type=Path)
    p.add_argument('--models',nargs='+',default=['RF','XGB','MLP','CNN','GRU','TGM','AdaPublic'])
    p.add_argument('--seeds',nargs='+',type=int,default=[42,73,101])
    p.add_argument('--protocols',nargs='+',default=['chronological','random_session'])
    p.add_argument('--length',type=int,default=16)
    args=p.parse_args();args.output.mkdir(parents=True,exist_ok=True)
    data=dict(np.load(args.data/'sequences.npz',allow_pickle=False));metadata=pd.read_csv(args.data/'sessions.csv')
    assert np.array_equal(data['session_id'],metadata.session_id)
    hashes={}
    for file in [Path(__file__),Path(__file__).with_name('sequence_models.py'),
                 Path(__file__).with_name('extract_sequences.py'),args.data/'sequences.npz',args.data/'sessions.csv']:
        hashes[file.name]=hashlib.sha256(file.read_bytes()).hexdigest()
    manifest={'files':hashes,'configuration':CONFIG,'torch':torch.__version__,'numpy':np.__version__,
              'labels':['dnstt','tcp-over-dns','tuns'],'note':'HKD tool classification, not resolver holdout or benign/tunnel detection'}
    manifest_path=args.output/'manifest.json'
    if manifest_path.exists():assert json.loads(manifest_path.read_text())['files']==hashes,'Use new result directory after code changes'
    manifest_path.write_text(json.dumps(manifest,indent=2))
    for protocol in args.protocols:
        train,val,test=partitions(metadata,protocol)
        for seed in args.seeds:
            for name in args.models:
                folder=args.output/f'{protocol}_{seed}_L{args.length}'/name.replace(':','_')
                if (folder/'result.json').exists():continue
                folder.mkdir(parents=True,exist_ok=True);start=perf_counter();training={}
                if name in ('RF','XGB'):
                    if name=='RF':model=RandomForestClassifier(n_estimators=100,random_state=seed,n_jobs=1)
                    else:model=XGBClassifier(n_estimators=100,max_depth=4,learning_rate=.1,n_jobs=1,
                                             tree_method='hist',random_state=seed,objective='multi:softprob',num_class=3)
                    model.fit(data['stats'][train],data['y'][train]);train_seconds=perf_counter()-start
                    val_prob=model.predict_proba(data['stats'][val]);test_prob=model.predict_proba(data['stats'][test])
                else:
                    model,x,training=fit(name,data,train,val,seed,args.length);train_seconds=perf_counter()-start
                    val_prob=predict(model,x,val);test_prob=predict(model,x,test)
                    torch.save({'state_dict':model.state_dict(),'name':name,'length':args.length,'training':training},folder/'weights.pt')
                result={'model':name,'protocol':protocol,'seed':seed,'length':args.length,'train_seconds':train_seconds,
                        'train_counts':np.bincount(data['y'][train],minlength=3).tolist(),
                        'validation_counts':np.bincount(data['y'][val],minlength=3).tolist(),
                        'test_counts':np.bincount(data['y'][test],minlength=3).tolist(),
                        'test':metrics(data['y'][test],test_prob),'validation':metrics(data['y'][val],val_prob),'training':training}
                arrays={'train_ids':train,'val_ids':val,'test_ids':test,'test_y':data['y'][test],
                        'val_y':data['y'][val],'test_prob':test_prob,'val_prob':val_prob}
                if name=='AdaPublic':
                    # Fixed support pool is disjoint from scoring for BOTH 0% and 10% comparisons.
                    rng=np.random.default_rng(20261201)
                    support=rng.choice(test,size=max(1,int(.1*len(test))),replace=False)
                    scored=np.array([i for i in test if i not in set(support)])
                    # Virtual time order aligns the three separately recorded tools by elapsed hour.
                    scored=scored[np.lexsort((metadata.session_id.iloc[scored],metadata.elapsed_hours.iloc[scored]))]
                    bank_ids=np.array(train);rng.shuffle(bank_ids)
                    bank_z=predict(model,x,bank_ids,features=True);scored_z=predict(model,x,scored,features=True)
                    support_z=predict(model,x,support,features=True)
                    result['adaptation']={}
                    for mode,sz,sy in [('frozen',None,None),('online0',None,None),('online10',support_z,data['y'][support])]:
                        pr,inserted=online_knn(bank_z,data['y'][bank_ids],scored_z,mode='frozen' if mode=='frozen' else 'online',
                                               support_z=sz,support_y=sy)
                        result['adaptation'][mode]={**metrics(data['y'][scored],pr),'updates':int(inserted.sum())}
                        arrays[mode+'_prob']=pr;arrays[mode+'_inserted']=inserted
                    result['adaptation_warning']='Self-built public-description prototype; not original AdaDoHTool loss or resolver experiment'
                    arrays.update({'support_ids':support,'scored_ids':scored,'scored_y':data['y'][scored],
                                   'bank_ids':bank_ids,'bank_z':bank_z,'scored_z':scored_z,'support_z':support_z})
                np.savez_compressed(folder/'scores.npz',**arrays)
                (folder/'result.json').write_text(json.dumps(result,indent=2))
                print(protocol,seed,name,'F1',round(result['test']['macro_f1'],4),'seconds',round(train_seconds,1),flush=True)


if __name__=='__main__':main()
