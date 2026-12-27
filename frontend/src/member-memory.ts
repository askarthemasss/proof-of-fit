import { Component, input, OnDestroy, OnInit, signal } from '@angular/core';

type Source = {document_id:string;title:string;source_version:string;ordinal:number};
type Memory = {id:string;summary:string;summary_sha256:string;document_id:string;title:string;source_url:string;source_version:string;document_sha256:string;chunk_sha256:string;ordinal:number;start_offset:number;end_offset:number;model_id:string;consent_version:string;created_at:string;authored_by:'member'};
type SearchHit = Memory & {cosine_score:number};
type MemoryDraft = {id:string;document_id:string;ordinal:number;summary:string;consent:true};
class MemoryApiError extends Error {constructor(readonly status:number){super('Memory action not confirmed');}}

@Component({selector:'member-memory',standalone:true,templateUrl:'./member-memory.html'})
export class MemberMemory implements OnInit, OnDestroy {
  readonly credential=input.required<string>();
  readonly onExpired=input.required<()=>void>();
  readonly modelEnabled=input.required<boolean>();
  readonly sources=input.required<Source[]>();
  readonly selectedSource=signal('');
  readonly summary=signal('');
  readonly consent=signal(false);
  readonly pendingDraft=signal<MemoryDraft|null>(null);
  readonly rows=signal<Memory[]>([]);
  readonly hits=signal<SearchHit[]>([]);
  readonly searched=signal(false);
  readonly query=signal('');
  readonly version=signal('');
  readonly forgetId=signal<string|null>(null);
  readonly busy=signal(false);
  readonly status=signal('');
  private alive=true;
  private searchEpoch=0;
  ngOnInit():void {void this.refresh();}
  ngOnDestroy():void {
    this.alive=false;++this.searchEpoch;this.pendingDraft.set(null);this.rows.set([]);this.hits.set([]);this.summary.set('');
    this.query.set('');this.consent.set(false);this.selectedSource.set('');this.forgetId.set(null);
  }
  private async request<T>(suffix:string,method='GET',body?:object):Promise<T>{
    const response=await fetch('/api/workspace/memory'+suffix,{
      cache:'no-store',credentials:'omit',redirect:'error',method,
      headers:{Authorization:'Bearer '+this.credential(),...(body?{'Content-Type':'application/json'}:{})},
      ...(body?{body:JSON.stringify(body)}:{})
    });
    if(!response.ok)throw new MemoryApiError(response.status);
    return (response.status===204?undefined:await response.json()) as T;
  }
  private failure(error:unknown,message:string):void {
    if(!this.alive)return;
    if(error instanceof MemoryApiError && error.status===401){this.onExpired()();return;}
    this.status.set(message);
  }
  private confirmSaved(row:Memory,message:string):void {
    this.rows.update(rows=>[row,...rows.filter(r=>r.id!==row.id)].slice(0,100));
    this.pendingDraft.set(null);this.summary.set('');this.consent.set(false);this.selectedSource.set('');
    this.setVersion(row.source_version);this.status.set(message);
  }
  async refresh():Promise<void>{
    if(this.busy())return;
    this.busy.set(true);
    try{
      const rows=await this.request<Memory[]>('');
      if(!this.alive)return;
      this.rows.set(rows);
      // A response may be lost after commit; reconcile by the original exact ID.
      const draft=this.pendingDraft();
      if(draft){
        const found=rows.find(row=>row.id===draft.id);
        if(found){this.confirmSaved(found,'Recovered your previously consented memory from storage.');return;}
      }
      this.hits.update(hits=>hits.filter(hit=>rows.some(row=>row.id===hit.id)));
      this.status.set(draft?'Memory not visible. Retry the same consented request identifier if needed.':'Your private memories refreshed.');
    }catch(error){this.failure(error,'Could not confirm memory list.');}
    finally{if(this.alive)this.busy.set(false);}
  }
  async save():Promise<void>{
    if(this.busy()||!this.modelEnabled())return;
    let draft=this.pendingDraft();
    if(!draft){
      const source=this.sources().find(s=>s.document_id+':'+s.ordinal===this.selectedSource());
      if(!source||!this.summary().trim()||!this.consent())return;
      draft={id:crypto.randomUUID(),document_id:source.document_id,ordinal:source.ordinal,summary:this.summary().trim(),consent:true};
      this.pendingDraft.set(draft);
    }
    this.busy.set(true);
    try{
      const row=await this.request<Memory>('','POST',draft);
      if(this.alive)this.confirmSaved(row,'Your explicitly consented summary and local vector were saved.');
    }catch(error){
      if(error instanceof MemoryApiError&&[404,409,413,415,422].includes(error.status)&&this.alive){
        this.pendingDraft.set(null);this.consent.set(false);
        this.failure(error,'Memory rejected: verify source, length, consent, sensitive content and 100-entry quota.');
      }else this.failure(error,'Save not confirmed. Refresh or retry the same consented request identifier.');
    }finally{if(this.alive)this.busy.set(false);}
  }
  private invalidateSearch():void {
    ++this.searchEpoch;this.hits.set([]);this.searched.set(false);
    this.status.set('Memory query or version changed. Search again.');
  }
  setQuery(value:string):void {
    if(this.query()===value)return;
    this.query.set(value);this.invalidateSearch();
  }
  setVersion(value:string):void {
    if(this.version()===value)return;
    this.version.set(value);this.invalidateSearch();
  }
  async search():Promise<void>{
    if(this.busy()||!this.modelEnabled()||!this.query().trim()||!this.version().trim())return;
    const epoch=++this.searchEpoch;
    const body={query:this.query().trim(),source_version:this.version().trim(),limit:5};
    this.busy.set(true);this.hits.set([]);this.searched.set(false);
    try{
      const hits=await this.request<SearchHit[]>('/search','POST',body);
      if(this.alive&&epoch===this.searchEpoch){this.hits.set(hits);this.searched.set(true);this.status.set('Private vector memory search completed; no agent actions or generated answer.');}
    }catch(error){if(epoch===this.searchEpoch||(error instanceof MemoryApiError&&error.status===401))this.failure(error,'Memory search failed. Use a valid non-sensitive query and verify the local model is enabled.');}
    finally{if(this.alive)this.busy.set(false);}
  }
  async forget(id:string):Promise<void>{
    if(this.busy()||this.forgetId()!==id)return;
    this.busy.set(true);
    try{
      await this.request<void>('/'+encodeURIComponent(id),'DELETE');
      if(this.alive){
        this.rows.update(rows=>rows.filter(row=>row.id!==id));this.hits.update(hits=>hits.filter(hit=>hit.id!==id));
        if(this.pendingDraft()?.id===id){this.pendingDraft.set(null);this.summary.set('');this.consent.set(false);}
        this.forgetId.set(null);this.status.set('Forgot the stored memory summary and vector from the active database.');
      }
    }catch(error){this.failure(error,'Forget not confirmed. Refresh before deciding whether to retry.');}
    finally{if(this.alive)this.busy.set(false);}
  }
}
