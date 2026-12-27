import { Component, input, OnDestroy, OnInit, signal } from '@angular/core';

type Rating = 'helpful'|'not_helpful';
type FeedbackView = {rating:Rating|null;updated_at:string|null;helpful:number;not_helpful:number;truncated:boolean};

class FeedbackError extends Error {
  constructor(readonly status:number){super('Feedback request not confirmed');}
}

@Component({selector:'assessment-feedback',standalone:true,templateUrl:'./assessment-feedback.html'})
export class AssessmentFeedback implements OnInit, OnDestroy {
  readonly assessmentId=input.required<string>();
  readonly credential=input.required<string>();
  readonly onExpired=input.required<()=>void>();
  readonly data=signal<FeedbackView|null>(null);
  readonly busy=signal(false);
  readonly status=signal('');
  private alive=true;

  ngOnInit():void {void this.refresh();}
  ngOnDestroy():void {this.alive=false;this.data.set(null);this.status.set('');}
  private async request(body?:{rating:Rating|null}):Promise<FeedbackView>{
    const response=await fetch('/api/workspace/assessments/'+encodeURIComponent(this.assessmentId())+'/feedback',{
      cache:'no-store',credentials:'omit',redirect:'error',method:body?'POST':'GET',
      headers:{Authorization:'Bearer '+this.credential(),...(body?{'Content-Type':'application/json'}:{})},
      ...(body?{body:JSON.stringify(body)}:{})
    });
    if(!response.ok)throw new FeedbackError(response.status);
    return await response.json() as FeedbackView;
  }
  private failure(error:unknown,message:string):void {
    if(!this.alive)return;
    this.data.set(null);
    if(error instanceof FeedbackError&&error.status===401){this.onExpired()();return;}
    this.status.set(message);
  }
  async refresh():Promise<void>{
    if(this.busy())return;
    this.busy.set(true);
    try {
      const data=await this.request();
      if(this.alive){this.data.set(data);this.status.set('Your saved feedback refreshed.');}
    }catch(error){this.failure(error,'Could not confirm feedback. Refresh before editing.');}
    finally{if(this.alive)this.busy.set(false);}
  }
  async save(rating:Rating|null):Promise<void>{
    if(this.busy()||!this.data())return;
    this.busy.set(true);
    try{
      const data=await this.request({rating});
      if(this.alive){this.data.set(data);this.status.set('Your feedback was saved.');}
    }catch(error){this.failure(error,'Feedback not confirmed. Refresh to check the saved rating before editing.');}
    finally{if(this.alive)this.busy.set(false);}
  }
}
