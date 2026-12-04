from datetime import datetime,timedelta
from sqlalchemy import select
from sqlalchemy.orm import Session
from backend.app.models.normalized_evidence import NormalizedEvidence
from backend.app.models.incident_evidence import IncidentEvidence

class IncidentCorrelationService:
    def __init__(self,db:Session)->None:
        self.db=db

    # Correlate evidence using time, service, environment and event relationships.
    def correlate(self,incident_id,*,window_seconds:int=30)->list[dict]:
        statement=select(NormalizedEvidence).join(IncidentEvidence,IncidentEvidence.normalized_evidence_id==NormalizedEvidence.id).where(IncidentEvidence.incident_id==incident_id).order_by(NormalizedEvidence.timestamp)
        events=list(self.db.scalars(statement).all())
        correlations=[]
        for index,event in enumerate(events):
            related=[]
            for candidate in events[max(0,index-20):index+21]:
                if candidate.id==event.id:
                    continue
                if abs((candidate.timestamp-event.timestamp).total_seconds())<=window_seconds and candidate.environment==event.environment:
                    related.append(candidate)
            if related:
                correlations.append({"event_id":str(event.id),"signal_time":event.timestamp.isoformat(),"service":event.service,"environment":event.environment,"event_type":event.event_type,"related_event_count":len(related),"related_event_ids":[str(item.id) for item in related],"correlation_score":round(min(1.0,len(related)/5),2)})
        return correlations