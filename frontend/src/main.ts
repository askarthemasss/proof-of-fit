import { Component, computed, signal } from '@angular/core';
import { bootstrapApplication } from '@angular/platform-browser';
import { AssessmentFeedback } from './assessment-feedback';
import { GuardedAgent } from './guarded-agent';
import { MemberMemory } from './member-memory';
import { EmbeddingJobs } from './embedding-jobs';
import { MetricsPanel, WorkspaceMetrics } from './metrics-panel';

type Version = '1.23.8' | '1.24.6';
type Principal = { tenant_name:string; display_name:string; tenant_id:string; member_id:string };
type Scenario = { id:string; base:Version; description:string };
type AssessmentSummary = { id:string; label:string; version:Version; scenario_id:string|null; created_at:string };
type Row = { requirement_id:string; requirement:string; observed_status:string; simulated_status:string; stale:boolean; reason:string; receipt_sha256:string; citations:{id:string;url:string}[] };
type Assessment = AssessmentSummary & { evidence:{candidate:string; simulation:boolean; live_verification:false; rows:Row[]} };
type DocumentSummary = {id:string;title:string;source_url:string;source_version:string;content_sha256:string;chunk_count:number;created_at:string};
type RetrievalMode = 'lexical'|'semantic'|'hybrid';
type SearchHit = {document_id:string;title:string;source_url:string;source_version:string;document_sha256:string;chunk_sha256:string;ordinal:number;start_offset:number;end_offset:number;text:string;rank:number;retrieval_mode:RetrievalMode;semantic_score:number|null;fusion_score:number|null;embedding_model:string|null;rerank_model:string|null};

class ApiError extends Error {
  constructor(readonly status:number) { super('Request could not be confirmed'); }
}

@Component({
  selector:'proof-workspace',
  standalone:true,
  imports:[AssessmentFeedback,GuardedAgent,MemberMemory,MetricsPanel,EmbeddingJobs],
  templateUrl:'./workspace.html'
})
export class Workspace {
  private token = '';
  agentCredential():string {return this.token;}
  readonly expireAgentSession=()=>{this.logout();this.status.set('Access expired or was revoked. Sign in again.');};
  private generation = 0;
  private searchEpoch = 0;
  readonly principal = signal<Principal|null>(null);
  readonly metrics = signal<WorkspaceMetrics|null>(null);
  readonly assessments = signal<AssessmentSummary[]>([]);
  readonly selected = signal<Assessment|null>(null);
  readonly documents = signal<DocumentSummary[]>([]);
  readonly documentTitle = signal('');
  readonly sourceUrl = signal('');
  readonly sourceVersion = signal('');
  readonly sourceText = signal('');
  readonly searchQuery = signal('');
  readonly modes = signal<RetrievalMode[]>(['lexical']);
  readonly searchMode = signal<RetrievalMode>('lexical');
  readonly hits = signal<SearchHit[]>([]);
  readonly searched = signal(false);
  readonly scenarios = signal<Scenario[]>([]);
  readonly version = signal<Version>('1.23.8');
  readonly scenario = signal('');
  readonly label = signal('');
  readonly busy = signal(false);
  readonly status = signal('');
  readonly availableScenarios = computed(() => this.scenarios().filter(s => s.base === this.version()));

  private async request<T>(path:string, token:string, body?:object):Promise<T> {
    const response = await fetch('/api/workspace/' + path, {
      cache:'no-store', credentials:'omit', redirect:'error',
      method:body ? 'POST' : 'GET',
      headers:{Authorization:'Bearer '+token,...(body ? {'Content-Type':'application/json'} : {})},
      ...(body ? {body:JSON.stringify(body)} : {})
    });
    if (!response.ok) throw new ApiError(response.status);
    return await response.json() as T;
  }

  async login(field:HTMLInputElement):Promise<void> {
    const offered = field.value.trim();
    field.value='';
    const generation = ++this.generation;
    this.reset();
    this.busy.set(true);
    try {
      const principal = await this.request<Principal>('me',offered);
      const entries = await this.request<AssessmentSummary[]>('assessments',offered);
      const docs = await this.request<DocumentSummary[]>('documents',offered);
      const caps = await this.request<{modes:RetrievalMode[]}>('retrieval-capabilities',offered);
      const fixtureResponse = await fetch('/api/scenarios',{cache:'no-store',credentials:'omit',redirect:'error'});
      if (!fixtureResponse.ok) throw new ApiError(fixtureResponse.status);
      const scenarios = await fixtureResponse.json() as Scenario[];
      if (generation !== this.generation) return;
      this.token = offered;
      this.principal.set(principal);
      this.assessments.set(entries);
      this.documents.set(docs);
      this.modes.set(caps.modes);
      this.scenarios.set(scenarios);
      this.status.set('Workspace opened.');
    } catch (error) {
      if (generation !== this.generation) return;
      this.status.set(error instanceof ApiError && error.status===401 ? 'Invalid, expired or revoked token.' : 'Workspace unavailable. Check the local server.');
    } finally {
      if (generation===this.generation) this.busy.set(false);
    }
  }
  private reset():void {
    this.token='';
    this.principal.set(null);
    this.metrics.set(null);
    this.assessments.set([]);
    this.selected.set(null);
    this.documents.set([]);
    this.documentTitle.set('');
    this.sourceUrl.set('');
    this.sourceVersion.set('');
    this.sourceText.set('');
    this.searchQuery.set('');
    this.modes.set(['lexical']);
    this.searchMode.set('lexical');
    this.hits.set([]);
    this.searched.set(false);
    this.scenarios.set([]);
    this.label.set('');
    this.scenario.set('');
    this.version.set('1.23.8');
    this.status.set('');
    this.busy.set(false);
  }
  logout():void {
    ++this.generation;
    this.reset();
    this.status.set('Signed out. Token cleared from this page.');
  }
  setVersion(value:string):void {
    if (value==='1.23.8'||value==='1.24.6') { this.version.set(value); this.scenario.set(''); }
  }

  private failure(error:unknown, write=false):void {
    if (error instanceof ApiError && error.status===401) {
      this.logout();
      this.status.set('Access expired or was revoked. Sign in again.');
    } else if (write) {
      this.status.set('Save was not confirmed. Refresh the list before trying again.');
    } else {
      this.status.set('Could not load results. Try refreshing the list.');
    }
  }

  async reload():Promise<void> {
    if (!this.token || this.busy()) return;
    const g=this.generation;
    this.busy.set(true);
    try {
      const data=await this.request<AssessmentSummary[]>('assessments',this.token);
      if(g===this.generation) {this.assessments.set(data);this.status.set('Assessment list refreshed.');}
    } catch (error) {if(g===this.generation)this.failure(error);}
    finally {if(g===this.generation)this.busy.set(false);}
  }

  async save():Promise<void> {
    if (!this.token || this.busy() || !this.label().trim()) return;
    const g=this.generation;
    this.busy.set(true);
    this.status.set('');
    try {
      const item=await this.request<Assessment>('assessments',this.token,{
        label:this.label().trim(),version:this.version(),scenario_id:this.scenario()||null
      });
      if(g!==this.generation)return;
      this.selected.set(item);
      this.assessments.update(items=>[item,...items.filter(i=>i.id!==item.id)].slice(0,100));
      this.label.set('');
      this.status.set('Saved historical assessment; no live verification was performed.');
    } catch(error) {if(g===this.generation)this.failure(error,true);}
    finally {if(g===this.generation)this.busy.set(false);}
  }

  async ingest():Promise<void> {
    if(!this.token||this.busy()||!this.documentTitle().trim()||!this.sourceUrl().trim()||
       !this.sourceVersion().trim()||!this.sourceText().trim())return;
    const g=this.generation;
    this.busy.set(true);
    try {
      const entry=await this.request<DocumentSummary>('documents',this.token,{
        title:this.documentTitle().trim(),
        source_url:this.sourceUrl().trim(),
        source_version:this.sourceVersion().trim(),
        text:this.sourceText()
      });
      if(g!==this.generation)return;
      this.documents.update(items=>[entry,...items].slice(0,100));
      this.sourceText.set('');
      this.documentTitle.set('');
      this.status.set('Source text indexed locally; citation metadata was not fetched.');
    } catch(error){
      if(g===this.generation){
        if(error instanceof ApiError && [413,415,422].includes(error.status))
          this.status.set('Invalid source or oversized input. Use plain text up to 65,536 UTF-8 bytes and an HTTPS citation without query or credentials.');
        else if(error instanceof ApiError && error.status===401)this.failure(error);
        else this.status.set('Indexing was not confirmed. Refresh recent documents before deciding whether to retry.');
      }
    } finally {if(g===this.generation)this.busy.set(false);}
  }

  async refreshDocuments():Promise<void> {
    if(!this.token||this.busy())return;
    const g=this.generation;
    this.busy.set(true);
    try {
      const docs=await this.request<DocumentSummary[]>('documents',this.token);
      if(g===this.generation){
        this.documents.set(docs);
        this.status.set('Recent documents refreshed. Check for your source before retrying.');
      }
    } catch(error){if(g===this.generation)this.failure(error);}
    finally {if(g===this.generation)this.busy.set(false);}
  }

  async loadVersionDocuments():Promise<void> {
    if(!this.token||this.busy()||!this.sourceVersion().trim())return;
    const g=this.generation;
    const version=this.sourceVersion().trim();
    this.busy.set(true);
    try {
      const docs=await this.request<DocumentSummary[]>('documents?source_version='+encodeURIComponent(version),this.token);
      if(g===this.generation){
        this.documents.set(docs);
        this.status.set(`Loaded ${docs.length} documents for the selected version, including older sources.`);
      }
    } catch(error){if(g===this.generation){
      if(error instanceof ApiError&&error.status===409)this.status.set('Version exceeds the 512-document bound. Choose a smaller version or use lexical search.');
      else this.failure(error);
    }} finally{if(g===this.generation)this.busy.set(false);}
  }

  async embedDocument(id:string):Promise<void> {
    if(!this.token||this.busy()||!this.modes().includes('semantic'))return;
    const g=this.generation;
    this.busy.set(true);
    try {
      const result=await this.request<{embedded_chunks:number}>('documents/'+encodeURIComponent(id)+'/embed',this.token,{});
      if(g===this.generation)this.status.set(`Local model index verified: ${result.embedded_chunks} chunks.`);
    } catch(error){if(g===this.generation)this.failure(error);}
    finally{if(g===this.generation)this.busy.set(false);}
  }

  private invalidateCorpusResults():void {
    ++this.searchEpoch;
    if(this.searched())this.status.set('Corpus query, version or mode changed. Search again.');
    this.hits.set([]);this.searched.set(false);
  }

  setSourceVersion(value:string):void {
    if(value!==this.sourceVersion()){this.sourceVersion.set(value);this.invalidateCorpusResults();}
  }

  setSearchQuery(value:string):void {
    if(value!==this.searchQuery()){this.searchQuery.set(value);this.invalidateCorpusResults();}
  }

  setSearchMode(value:string):void {
    if(this.modes().includes(value as RetrievalMode)&&value!==this.searchMode()){
      this.searchMode.set(value as RetrievalMode);this.invalidateCorpusResults();
    }
  }

  async search():Promise<void> {
    if(!this.token||this.busy()||!this.searchQuery().trim()||!this.sourceVersion().trim())return;
    const g=this.generation;
    const epoch=this.searchEpoch;
    this.busy.set(true);
    this.hits.set([]);
    this.searched.set(false);
    try {
      const hits=await this.request<SearchHit[]>('search',this.token,{
        query:this.searchQuery().trim(),source_version:this.sourceVersion().trim(),limit:5,mode:this.searchMode()
      });
      if(g!==this.generation)return;
      if(epoch!==this.searchEpoch){this.status.set('Corpus query, version or mode changed. Search again.');return;}
      this.hits.set(hits);
      this.searched.set(true);
      this.status.set(hits.length?`${hits[0].retrieval_mode} retrieval results from your versioned corpus.`:'No matching source chunks in this version.');
    } catch(error){if(g===this.generation){
      if(error instanceof ApiError&&error.status===401)this.failure(error);
      else if(epoch!==this.searchEpoch)this.status.set('Corpus query, version or mode changed. Search again.');
      else if(error instanceof ApiError&&error.status===409)this.status.set('Semantic corpus incomplete or too large. Embed existing documents or choose lexical search.');
      else this.failure(error);
    }}
    finally {if(g===this.generation)this.busy.set(false);}
  }

  async refreshMetrics():Promise<void> {
    if(!this.token||this.busy())return;
    const g=this.generation;
    this.busy.set(true);
    try {
      const data=await this.request<WorkspaceMetrics>('metrics',this.token);
      if(g===this.generation){this.metrics.set(data);this.status.set('My execution metrics refreshed.');}
    } catch(error){if(g===this.generation)this.failure(error);}
    finally {if(g===this.generation)this.busy.set(false);}
  }

  async inspect(id:string):Promise<void> {
    if(!this.token||this.busy())return;
    const g=this.generation;
    this.busy.set(true);
    try {
      const entry=await this.request<Assessment>('assessments/'+encodeURIComponent(id),this.token);
      if(g===this.generation){this.selected.set(entry);this.status.set('Saved historical evidence loaded.');}
    } catch(error){if(g===this.generation)this.failure(error);}
    finally {if(g===this.generation)this.busy.set(false);}
  }
}

bootstrapApplication(Workspace).catch(()=>{document.body.textContent='Workspace failed to initialize.';});
