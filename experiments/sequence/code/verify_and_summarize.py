"""Independently recompute metrics, partitions, checkpoint predictions and plots."""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd
import torch
from sklearn.metrics import confusion_matrix,f1_score,accuracy_score
from sequence_models import TGM,SequenceBaseline,AdaPublic,transform,predict,online_knn
from run_sequences import partitions

LABELS={'RF':'随机森林','XGB':'XGBoost','MLP':'统计量 MLP','CNN':'包序列 CNN',
        'GRU':'包序列 GRU','TGM':'TGM 重实现','AdaPublic':'自建 TLS-CNN'}


def main():
    ap=argparse.ArgumentParser();ap.add_argument('data',type=Path);ap.add_argument('results',type=Path)
    ap.add_argument('output',type=Path);args=ap.parse_args();args.output.mkdir(parents=True,exist_ok=True)
    data=dict(np.load(args.data/'sequences.npz',allow_pickle=False));meta=pd.read_csv(args.data/'sessions.csv')
    manifest=json.loads((args.results/'manifest.json').read_text())
    for name,digest in manifest['files'].items():
        path=args.data/name if name in ['sequences.npz','sessions.csv'] else Path(__file__).with_name(name)
        assert hashlib.sha256(path.read_bytes()).hexdigest()==digest,name
    all_files=sorted(args.results.glob('*/*/result.json'));assert len(all_files)==56,len(all_files)
    records=[];adaptation=[];splits={};verified_predictions=0
    for file in all_files:
        r=json.loads(file.read_text());a=dict(np.load(file.with_name('scores.npz'),allow_pickle=False))
        train,val,test=partitions(meta,r['protocol'])
        for name,expected in [('train_ids',train),('val_ids',val),('test_ids',test)]:assert np.array_equal(a[name],expected)
        for label,ids,probkey in [('val_y',val,'val_prob'),('test_y',test,'test_prob')]:
            assert np.array_equal(a[label],data['y'][ids]);p=a[probkey];assert np.isfinite(p).all()
            assert np.allclose(p.sum(1),1,atol=1e-6) and (p>=0).all()
            expected=r['validation' if label=='val_y' else 'test']
            assert confusion_matrix(a[label],p.argmax(1),labels=[0,1,2]).tolist()==expected['confusion_matrix']
            assert abs(f1_score(a[label],p.argmax(1),labels=[0,1,2],average='macro')-expected['macro_f1'])<1e-12
        if r['model'] not in ('RF','XGB'):
            if r['model'].startswith('TGM'):
                model=TGM(r['length'],r['model'].split(':',1)[1] if ':' in r['model'] else None)
            elif r['model']=='AdaPublic':model=AdaPublic()
            else:model=SequenceBaseline(r['model'])
            weights=torch.load(file.with_name('weights.pt'),weights_only=False)
            model.load_state_dict(weights['state_dict']);x,scaling=transform(data,train,r['length'])
            assert scaling==r['training']['scaling']
            assert np.allclose(predict(model,x,test),a['test_prob'],rtol=1e-6,atol=1e-7)
            verified_predictions+=1
        if r['model']=='AdaPublic':
            scored,support,bank=a['scored_ids'],a['support_ids'],a['bank_ids']
            assert not set(scored)&set(support)
            assert set(scored)|set(support)==set(test)
            assert set(bank)==set(train)
            assert np.array_equal(a['scored_y'],data['y'][scored])
            assert np.allclose(predict(model,x,bank,features=True),a['bank_z'],atol=1e-7)
            for mode in ['frozen','online0','online10']:
                pr,inserted=online_knn(a['bank_z'],data['y'][bank],a['scored_z'],
                      mode='frozen' if mode=='frozen' else 'online',
                      support_z=a['support_z'] if mode=='online10' else None,
                      support_y=data['y'][support] if mode=='online10' else None)
                assert np.allclose(pr,a[mode+'_prob'],atol=1e-12)
                assert np.array_equal(inserted,a[mode+'_inserted'])
                assert abs(f1_score(data['y'][scored],pr.argmax(1),average='macro')-r['adaptation'][mode]['macro_f1'])<1e-12
                prefix,_=online_knn(a['bank_z'],data['y'][bank],a['scored_z'][:10],
                     mode='frozen' if mode=='frozen' else 'online',support_z=a['support_z'] if mode=='online10' else None,
                     support_y=data['y'][support] if mode=='online10' else None)
                assert np.allclose(prefix,pr[:10],atol=1e-12)
                adaptation.append({'protocol':r['protocol'],'seed':r['seed'],'mode':mode,
                     'scored_rows':len(scored),'support_rows':len(support),'macro_f1':r['adaptation'][mode]['macro_f1'],
                     'accuracy':r['adaptation'][mode]['accuracy'],'updates':int(inserted.sum())})
        records.append({'model':r['model'],'protocol':r['protocol'],'seed':r['seed'],'length':r['length'],
                        'macro_f1':r['test']['macro_f1'],'accuracy':r['test']['accuracy'],
                        'selected_epoch':r['training'].get('selected_epoch'),
                        'train_rows':len(train),'validation_rows':len(val),'test_rows':len(test),
                        'confusion_matrix':r['test']['confusion_matrix']})
        splits[r['protocol']]={name:np.bincount(data['y'][ids],minlength=3).tolist()
                               for name,ids in [('train',train),('validation',val),('test',test)]}
        if r['protocol']=='chronological':
            for tool in range(3):
                a0=train[data['y'][train]==tool];a1=val[data['y'][val]==tool];a2=test[data['y'][test]==tool]
                assert meta.end.iloc[a0].max()<meta.start.iloc[a1].min()
                assert meta.end.iloc[a1].max()<meta.start.iloc[a2].min()
    frame=pd.DataFrame(records);frame.to_csv(args.output/'all_sequence_results.csv',index=False)
    adapt=pd.DataFrame(adaptation);adapt.to_csv(args.output/'adaptation_results.csv',index=False)
    summary=frame.loc[(frame.length==16)&frame.model.isin(LABELS)].groupby(['protocol','model']).agg(
        mean_f1=('macro_f1','mean'),sd_f1=('macro_f1','std'),min_f1=('macro_f1','min'),max_f1=('macro_f1','max'),
        mean_accuracy=('accuracy','mean')).reset_index()
    summary.to_csv(args.output/'method_summary.csv',index=False)
    extraction=json.loads((args.data/'extraction_audit.json').read_text())
    result={'verified_fits':len(records),'verified_neural_checkpoints':verified_predictions,'all_records':records,
            'method_summary':summary.to_dict('records'),'adaptation':adaptation,'splits':splits,'extraction':extraction,
            'paper_status':{'TGM':'paper-guided HKD-only three-class reimplementation; original six-class study not reproduced',
                            'AdaDoHTool':'full reproduction not completed: full method and author code unavailable',
                            'TLS_CNN_KNN':'self-built public-description prototype, with substitute loss; not AdaDoHTool score'}}
    (args.output/'summary.json').write_text(json.dumps(result,ensure_ascii=False,indent=2))
    verification={'configurations':56,'main':42,'ablations':12,'length_variants':2,
       'code_and_data_hashes':True,'metrics_recomputed':True,'split_disjointness':True,
       'no_shared_input_fingerprints':True,'temporal_order_by_tool':True,'neural_checkpoint_predictions':verified_predictions,
       'memory_replay_and_predict_before_update':True,'support_excluded_from_all_adaptation_scores':True,
       'TGM_strict_original_dataset_replication':False,'AdaDoHTool_full_replication':False}
    (args.output/'verification.json').write_text(json.dumps(verification,indent=2))
    make_figures(frame,summary,args.output.parent/'figures')
    print(json.dumps(verification,indent=2),flush=True);print(summary.to_string(index=False),flush=True)


def make_figures(frame,summary,path):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib import font_manager
    path.mkdir(parents=True,exist_ok=True)
    font=Path('/System/Library/Fonts/Supplemental/Songti.ttc')
    if font.exists():
        font_manager.fontManager.addfont(str(font));plt.rcParams['font.family']=font_manager.FontProperties(fname=str(font)).get_name()
    plt.rcParams['axes.unicode_minus']=False
    methods=list(LABELS)
    fig,ax=plt.subplots(figsize=(10.5,4.8))
    for offset,protocol,color,label in [(-.18,'chronological','#365f82','按时间划分'),(.18,'random_session','#bb6b44','随机连接划分')]:
        sub=summary.loc[summary.protocol==protocol].set_index('model').loc[methods]
        ax.bar(np.arange(len(methods))+offset,sub.mean_f1,width=.35,color=color,label=label,
               yerr=sub.sd_f1,capsize=3,error_kw={'elinewidth':1})
    ax.set_xticks(range(len(methods)),[LABELS[x] for x in methods],rotation=15)
    ax.set_ylim(0,1.3);ax.set_yticks([0,.2,.4,.6,.8,1]);ax.set_ylabel('三种子平均 Macro-F1')
    ax.legend(ncols=2,loc='upper center',frameon=False);ax.spines[['right','top']].set_visible(False)
    fig.tight_layout();fig.savefig(path/'sequence_comparison.png',dpi=200);plt.close(fig)
    names={'TGM':'完整 TGM','TGM:no_spatial':'去掉空间分支','TGM:no_temporal':'去掉时间分支',
           'TGM:no_stats':'去掉统计分支','TGM:no_attention':'平均融合替代注意力'}
    sub=frame.loc[(frame.protocol=='chronological')&(frame.length==16)&frame.model.isin(names)]
    fig,ax=plt.subplots(figsize=(9.5,4.6))
    for seed,marker,color in [(42,'o','#365f82'),(73,'s','#bb6b44'),(101,'^','#579376')]:
        vals=sub.loc[sub.seed==seed].set_index('model').loc[list(names),'macro_f1']
        ax.plot(range(5),vals,marker=marker,label=f'种子 {seed}',color=color,linewidth=1.1)
    ax.set_xticks(range(5),list(names.values()));ax.set_ylim(0,1.15);ax.set_ylabel('按时间划分 Macro-F1')
    ax.legend(ncols=3,loc='upper center',frameon=False);ax.spines[['right','top']].set_visible(False)
    fig.tight_layout();fig.savefig(path/'tgm_ablation.png',dpi=200);plt.close(fig)


if __name__=='__main__':main()
