# Throughline event catalog

Every ledger event type that can reach a webhook subscriber, generated from the LinkML event classes. Each event arrives as a CloudEvents 1.0 JSON message signed with Standard Webhooks headers; the payload modes are `thin`, `delta` and `full`. Receivers dedupe on the event `id`. A request sent by `tl webhook test` carries the extra header `webhook-test: 1`; real deliveries never do.

## Event types

| Event type | CloudEvents type | Summary |
|---|---|---|
| [`Account.Created`](#accountcreated) | `tl.core.Account.Created.v1` | An account was created. |
| [`Account.Disabled`](#accountdisabled) | `tl.core.Account.Disabled.v1` | An account was disabled: it cannot sign in and its sessions and agent tokens stop working. |
| [`Account.Enabled`](#accountenabled) | `tl.core.Account.Enabled.v1` | A disabled account was enabled again. |
| [`Account.ModuleRoleGranted`](#accountmodulerolegranted) | `tl.core.Account.ModuleRoleGranted.v1` | A module role was granted to an account on a project and module. |
| [`Account.ModuleRoleRevoked`](#accountmodulerolerevoked) | `tl.core.Account.ModuleRoleRevoked.v1` | A module role was revoked from an account on a project and module. |
| [`Account.PasswordChanged`](#accountpasswordchanged) | `tl.core.Account.PasswordChanged.v1` | The password of an account was set or changed. |
| [`Account.RolesSet`](#accountrolesset) | `tl.core.Account.RolesSet.v1` | The roles of an account were replaced. |
| [`Action.Completed`](#actioncompleted) | `tl.core.Action.Completed.v1` | The executor finished the action. |
| [`Action.Failed`](#actionfailed) | `tl.core.Action.Failed.v1` | The action failed for good (not retried any more). |
| [`Action.Requested`](#actionrequested) | `tl.core.Action.Requested.v1` | An action was requested on records. |
| [`Action.Running`](#actionrunning) | `tl.core.Action.Running.v1` | A worker started an attempt. |
| [`ActionDefinition.Defined`](#actiondefinitiondefined) | `tl.core.ActionDefinition.Defined.v1` | An action was defined (version 1). |
| [`ActionDefinition.Retired`](#actiondefinitionretired) | `tl.core.ActionDefinition.Retired.v1` | An action was retired: it can no longer be invoked; its invocations stay readable. |
| [`ActionDefinition.Revised`](#actiondefinitionrevised) | `tl.core.ActionDefinition.Revised.v1` | An action was revised; the event carries the whole new definition and the row is replaced. |
| [`ActionDefinition.SecretRotated`](#actiondefinitionsecretrotated) | `tl.core.ActionDefinition.SecretRotated.v1` | A new signing secret was issued for a webhook action; the previous one keeps verifying until the overlap ends. |
| [`ActivityRef.Defined`](#activityrefdefined) | `tl.core.ActivityRef.Defined.v1` | The first link to an activity made its reference. |
| [`ActivityRef.PresenceChanged`](#activityrefpresencechanged) | `tl.core.ActivityRef.PresenceChanged.v1` | A publication found the activity gone from the schedule (present false) or back (present true). |
| [`Adoption.Pinned`](#adoptionpinned) | `tl.core.Adoption.Pinned.v1` | A project pinned a version of a company package. |
| [`Agent.Resumed`](#agentresumed) | `tl.core.Agent.Resumed.v1` | An admin resumed a stopped agent. |
| [`Agent.Stopped`](#agentstopped) | `tl.core.Agent.Stopped.v1` | An admin stopped an agent. |
| [`AgentToken.Issued`](#agenttokenissued) | `tl.core.AgentToken.Issued.v1` | An agent token was issued. |
| [`AgentToken.Revoked`](#agenttokenrevoked) | `tl.core.AgentToken.Revoked.v1` | An agent token was revoked and no longer authenticates. |
| [`Assignment.Accepted`](#assignmentaccepted) | `tl.core.Assignment.Accepted.v1` | The assignee, or the crew's foreman, accepted the assignment. |
| [`Assignment.Cancelled`](#assignmentcancelled) | `tl.core.Assignment.Cancelled.v1` | An offered, countered, accepted or done assignment was cancelled. |
| [`Assignment.Confirmed`](#assignmentconfirmed) | `tl.core.Assignment.Confirmed.v1` | A controller confirmed the assignment. |
| [`Assignment.CounterAnswered`](#assignmentcounteranswered) | `tl.core.Assignment.CounterAnswered.v1` | The offerer, or a controller, accepted or rejected the proposed window. |
| [`Assignment.Countered`](#assignmentcountered) | `tl.core.Assignment.Countered.v1` | The assignee, or the crew's foreman, proposed another window. |
| [`Assignment.Declined`](#assignmentdeclined) | `tl.core.Assignment.Declined.v1` | The assignee, or the crew's foreman, declined the assignment. |
| [`Assignment.Done`](#assignmentdone) | `tl.core.Assignment.Done.v1` | The assignee, or a member of the crew, marked the assignment done. |
| [`Assignment.Missed`](#assignmentmissed) | `tl.core.Assignment.Missed.v1` | The offerer, or a controller, marked the work missed after its window. |
| [`Assignment.Offered`](#assignmentoffered) | `tl.core.Assignment.Offered.v1` | An assignment was offered. |
| [`Assignment.OnSite`](#assignmentonsite) | `tl.core.Assignment.OnSite.v1` | The assignee, or a member of the crew, said they are on site. |
| [`Assignment.OnTheWay`](#assignmentontheway) | `tl.core.Assignment.OnTheWay.v1` | The assignee, or a member of the crew, said the work is on the way. |
| [`Binding.Activated`](#bindingactivated) | `tl.core.Binding.Activated.v1` | The person proved the address; the binding is active. |
| [`Binding.Created`](#bindingcreated) | `tl.core.Binding.Created.v1` | A binding was created, pending proof of its address. |
| [`Binding.Ended`](#bindingended) | `tl.core.Binding.Ended.v1` | The binding ended. |
| [`Binding.NoticesOnly`](#bindingnoticesonly) | `tl.core.Binding.NoticesOnly.v1` | The binding became notices only: nothing that arrives acts as the person. |
| [`Binding.OptedIn`](#bindingoptedin) | `tl.core.Binding.OptedIn.v1` | The person agreed to receive notices. |
| [`Binding.OptedOut`](#bindingoptedout) | `tl.core.Binding.OptedOut.v1` | The person opted out; nothing goes out after it. |
| [`Binding.RelayOptedIn`](#bindingrelayoptedin) | `tl.core.Binding.RelayOptedIn.v1` | The person agreed to have thread messages relayed to this address (ADR-0038 B). |
| [`Binding.RelayOptedOut`](#bindingrelayoptedout) | `tl.core.Binding.RelayOptedOut.v1` | The person withdrew the relay opt-in. |
| [`CWA.Defined`](#cwadefined) | `tl.core.CWA.Defined.v1` | A construction work area was defined. |
| [`CWA.Retired`](#cwaretired) | `tl.core.CWA.Retired.v1` | An area was retired. |
| [`CWA.Revised`](#cwarevised) | `tl.core.CWA.Revised.v1` | The name or location of an area changed. |
| [`CWP.AllocatedToWbs`](#cwpallocatedtowbs) | `tl.core.CWP.AllocatedToWbs.v1` | The WBS allocation of a package was replaced. |
| [`CWP.Defined`](#cwpdefined) | `tl.core.CWP.Defined.v1` | A construction work package was created. |
| [`CWP.Released`](#cwpreleased) | `tl.core.CWP.Released.v1` | A package was released for IWP development. |
| [`CWP.Revised`](#cwprevised) | `tl.core.CWP.Revised.v1` | Fields of a construction work package changed. |
| [`Certification.Made`](#certificationmade) | `tl.core.Certification.Made.v1` | A person certified a published snapshot as a schedule of record. |
| [`Channel.DeliveryUpdated`](#channeldeliveryupdated) | `tl.core.Channel.DeliveryUpdated.v1` | The adapter reported a new status for a sent message. |
| [`Channel.MessageReceived`](#channelmessagereceived) | `tl.core.Channel.MessageReceived.v1` | A message arrived from a bound address. |
| [`Channel.MessageSent`](#channelmessagesent) | `tl.core.Channel.MessageSent.v1` | A message was handed to the adapter. |
| [`Checklist.Created`](#checklistcreated) | `tl.core.Checklist.Created.v1` | A checklist was created. |
| [`Checklist.Edited`](#checklistedited) | `tl.core.Checklist.Edited.v1` | A draft checklist was edited; only fields that changed are present. |
| [`Checklist.Published`](#checklistpublished) | `tl.core.Checklist.Published.v1` | A checklist was published. |
| [`Checklist.Retired`](#checklistretired) | `tl.core.Checklist.Retired.v1` | A checklist was retired. |
| [`CodeValue.Closed`](#codevalueclosed) | `tl.core.CodeValue.Closed.v1` | A code value was superseded by another or retired; it still resolves for old records. |
| [`CodeValue.Defined`](#codevaluedefined) | `tl.core.CodeValue.Defined.v1` | A value was added to a code list. |
| [`Commercial.Assessed`](#commercialassessed) | `tl.core.Commercial.Assessed.v1` | The other party assessed an issued Commercial item: agreed, disputed or partially agreed, with the value they assessed. |
| [`Commercial.Defined`](#commercialdefined) | `tl.core.Commercial.Defined.v1` | A Commercial item (early warning, change notice, claim ...) was raised. |
| [`Commercial.Updated`](#commercialupdated) | `tl.core.Commercial.Updated.v1` | The domain fields of a Commercial item that is not yet issued changed. |
| [`Constraint.Assigned`](#constraintassigned) | `tl.core.Constraint.Assigned.v1` | A constraint was assigned to an owner. |
| [`Constraint.Cleared`](#constraintcleared) | `tl.core.Constraint.Cleared.v1` | A constraint was cleared. |
| [`Constraint.Raised`](#constraintraised) | `tl.core.Constraint.Raised.v1` | A constraint was raised on a record. |
| [`Constraint.Withdrawn`](#constraintwithdrawn) | `tl.core.Constraint.Withdrawn.v1` | A constraint was withdrawn (raised in error or no longer applies). |
| [`ContractClause.Defined`](#contractclausedefined) | `tl.core.ContractClause.Defined.v1` | A contract clause was entered. |
| [`ContractClause.Retired`](#contractclauseretired) | `tl.core.ContractClause.Retired.v1` | A clause was retired; clocks that cited it keep their reference. |
| [`Correspondence.ClearanceGranted`](#correspondenceclearancegranted) | `tl.core.Correspondence.ClearanceGranted.v1` | An account was named as able to read a privileged item (ADR-0016). |
| [`Correspondence.ClearanceWithdrawn`](#correspondenceclearancewithdrawn) | `tl.core.Correspondence.ClearanceWithdrawn.v1` | An account was removed from the readers of a privileged item. |
| [`Correspondence.ConfidentialityChanged`](#correspondenceconfidentialitychanged) | `tl.core.Correspondence.ConfidentialityChanged.v1` | The confidentiality class of an item changed (a controller's act, ADR-0016). |
| [`Correspondence.Defined`](#correspondencedefined) | `tl.core.Correspondence.Defined.v1` | A correspondence item was received, drafted or logged. |
| [`Correspondence.Issued`](#correspondenceissued) | `tl.core.Correspondence.Issued.v1` | An outgoing item was issued: its text was rendered to a PDF (stored in the slot `rendition`) and sent. |
| [`Correspondence.Reclassified`](#correspondencereclassified) | `tl.core.Correspondence.Reclassified.v1` | The domain or subtype of an item changed before it was issued. |
| [`Correspondence.Responded`](#correspondenceresponded) | `tl.core.Correspondence.Responded.v1` | An answer to an item was issued or received. |
| [`Correspondence.Superseded`](#correspondencesuperseded) | `tl.core.Correspondence.Superseded.v1` | An item was replaced by another item; it stays in the ledger. |
| [`Correspondence.ThreadAssigned`](#correspondencethreadassigned) | `tl.core.Correspondence.ThreadAssigned.v1` | An item joined a thread, and optionally answers another item. |
| [`Correspondence.Triaged`](#correspondencetriaged) | `tl.core.Correspondence.Triaged.v1` | A person confirmed the domain and subtype of a received item, with the records it refers to and the clocks that were started. |
| [`Correspondence.Updated`](#correspondenceupdated) | `tl.core.Correspondence.Updated.v1` | The register fields of a draft or received item changed (the subject changes through the core `Record.Updated`). |
| [`CorrespondenceThread.Defined`](#correspondencethreaddefined) | `tl.core.CorrespondenceThread.Defined.v1` | A thread was opened by its first item. |
| [`CorrespondenceThread.ItemAdded`](#correspondencethreaditemadded) | `tl.core.CorrespondenceThread.ItemAdded.v1` | An item joined the thread. |
| [`CorrespondenceThread.StateChanged`](#correspondencethreadstatechanged) | `tl.core.CorrespondenceThread.StateChanged.v1` | A thread was closed or reopened. |
| [`CostCode.Defined`](#costcodedefined) | `tl.core.CostCode.Defined.v1` | A cost code was registered (by the first snapshot that names it). |
| [`CostCode.MeasuresRecorded`](#costcodemeasuresrecorded) | `tl.core.CostCode.MeasuresRecorded.v1` | A snapshot stated the figures of a cost code. |
| [`CostCode.Revised`](#costcoderevised) | `tl.core.CostCode.Revised.v1` | A snapshot changed the description, parent or unit of measure of an existing cost code. |
| [`CostSnapshot.Defined`](#costsnapshotdefined) | `tl.core.CostSnapshot.Defined.v1` | A period of figures was imported. |
| [`Crew.Disbanded`](#crewdisbanded) | `tl.core.Crew.Disbanded.v1` | The crew was disbanded. |
| [`Crew.ForemanSet`](#crewforemanset) | `tl.core.Crew.ForemanSet.v1` | A member became foreman. |
| [`Crew.Formed`](#crewformed) | `tl.core.Crew.Formed.v1` | A crew was formed. |
| [`Crew.MemberAdded`](#crewmemberadded) | `tl.core.Crew.MemberAdded.v1` | A person joined the crew. |
| [`Crew.MemberEnded`](#crewmemberended) | `tl.core.Crew.MemberEnded.v1` | A person's time in the crew was ended. |
| [`Cwp.PartyAssigned`](#cwppartyassigned) | `tl.core.Cwp.PartyAssigned.v1` | A construction work package was assigned to a party. |
| [`Cwp.SubcontractProgressRecorded`](#cwpsubcontractprogressrecorded) | `tl.core.Cwp.SubcontractProgressRecorded.v1` | Progress of a subcontracted construction work package was recorded from a file. |
| [`DerivedDocument.ContentRecorded`](#deriveddocumentcontentrecorded) | `tl.core.DerivedDocument.ContentRecorded.v1` | One extractor pass over a source file finished: a new content revision of the derived document. |
| [`DerivedDocument.Defined`](#deriveddocumentdefined) | `tl.core.DerivedDocument.Defined.v1` | A derived document was opened for a source revision and a document schema. |
| [`DerivedDocument.PublicationCompensated`](#deriveddocumentpublicationcompensated) | `tl.core.DerivedDocument.PublicationCompensated.v1` | The publication of a derived document was rolled back: reversing events for everything its import made were appended under a correlation id of their own. |
| [`DerivedDocument.Published`](#deriveddocumentpublished) | `tl.core.DerivedDocument.Published.v1` | The rows of a valid content revision were published into target records as one correlated import. |
| [`DerivedDocument.Validated`](#deriveddocumentvalidated) | `tl.core.DerivedDocument.Validated.v1` | A content revision was checked against a document schema version. |
| [`Distribution.Issued`](#distributionissued) | `tl.core.Distribution.Issued.v1` | A form was distributed: who is asked for it, how often and until when. |
| [`Distribution.Withdrawn`](#distributionwithdrawn) | `tl.core.Distribution.Withdrawn.v1` | A distribution was withdrawn; the form is no longer due from anyone through it. |
| [`Document.CurrentRevisionChanged`](#documentcurrentrevisionchanged) | `tl.core.Document.CurrentRevisionChanged.v1` | The revision in force for a document changed (an issue, a supersession or a void). |
| [`Document.Defined`](#documentdefined) | `tl.core.Document.Defined.v1` | A document was registered under its number. |
| [`Document.Superseded`](#documentsuperseded) | `tl.core.Document.Superseded.v1` | A document was replaced by another document; it stays in the ledger and its links go stale. |
| [`Document.Updated`](#documentupdated) | `tl.core.Document.Updated.v1` | The register fields of a document changed (the title changes through the core `Record.Updated`). |
| [`DocumentSchema.Defined`](#documentschemadefined) | `tl.core.DocumentSchema.Defined.v1` | A version of a document schema was registered. |
| [`DocumentSchema.Retired`](#documentschemaretired) | `tl.core.DocumentSchema.Retired.v1` | A version of a document schema was retired; documents that named it keep it. |
| [`EWPRef.Defined`](#ewprefdefined) | `tl.core.EWPRef.Defined.v1` | An engineering work package of the owner was recorded. |
| [`EWPRef.Updated`](#ewprefupdated) | `tl.core.EWPRef.Updated.v1` | The status, dates or constraint flag of an engineering package changed. |
| [`Enricher.Disabled`](#enricherdisabled) | `tl.core.Enricher.Disabled.v1` | An enricher was switched off. |
| [`Enricher.Enabled`](#enricherenabled) | `tl.core.Enricher.Enabled.v1` | An enricher was switched on. |
| [`Enricher.Registered`](#enricherregistered) | `tl.core.Enricher.Registered.v1` | An enricher was registered. |
| [`Enricher.Revised`](#enricherrevised) | `tl.core.Enricher.Revised.v1` | An enricher's registration changed; the event carries the whole new registration. |
| [`Enrichment.Accepted`](#enrichmentaccepted) | `tl.core.Enrichment.Accepted.v1` | A person (or the enricher's own auto policy) accepted a value: it is now written to the enricher's layer of the record. |
| [`Enrichment.Proposed`](#enrichmentproposed) | `tl.core.Enrichment.Proposed.v1` | An enricher proposed a value for a property of its own layer of a record. |
| [`Enrichment.Rejected`](#enrichmentrejected) | `tl.core.Enrichment.Rejected.v1` | A value was rejected by a person, or replaced by a newer proposal. |
| [`Feed.Edited`](#feededited) | `tl.core.Feed.Edited.v1` | A post was edited. |
| [`Feed.Posted`](#feedposted) | `tl.core.Feed.Posted.v1` | A post was made in a project feed. |
| [`Feed.Reacted`](#feedreacted) | `tl.core.Feed.Reacted.v1` | A reaction was set or cleared on a post. |
| [`Feed.Retracted`](#feedretracted) | `tl.core.Feed.Retracted.v1` | A post was retracted. |
| [`File.Processed`](#fileprocessed) | `tl.core.File.Processed.v1` | A file passed its scan and is available. |
| [`File.Rejected`](#filerejected) | `tl.core.File.Rejected.v1` | A file failed its scan and was rejected. |
| [`File.Uploaded`](#fileuploaded) | `tl.core.File.Uploaded.v1` | A file was uploaded and attached to a record; it is quarantined until its scan finishes. |
| [`GasTest.Recorded`](#gastestrecorded) | `tl.core.GasTest.Recorded.v1` | A gas test was recorded. |
| [`IWP.Created`](#iwpcreated) | `tl.core.IWP.Created.v1` | An interim work package was created. |
| [`IWP.DocumentPinned`](#iwpdocumentpinned) | `tl.core.IWP.DocumentPinned.v1` | A document revision was pinned to an interim work package. |
| [`IWP.FieldCompleted`](#iwpfieldcompleted) | `tl.core.IWP.FieldCompleted.v1` | Field work on an interim work package was completed. |
| [`IWP.Held`](#iwpheld) | `tl.core.IWP.Held.v1` | An interim work package was put on hold. |
| [`IWP.HoldReleased`](#iwpholdreleased) | `tl.core.IWP.HoldReleased.v1` | The hold on an interim work package was lifted into a re-check. |
| [`IWP.Issued`](#iwpissued) | `tl.core.IWP.Issued.v1` | An interim work package was issued to its foreman. |
| [`IWP.ProgressRecorded`](#iwpprogressrecorded) | `tl.core.IWP.ProgressRecorded.v1` | The earned progress of an interim work package was recorded. |
| [`IWP.ReadinessEvaluated`](#iwpreadinessevaluated) | `tl.core.IWP.ReadinessEvaluated.v1` | The readiness of an interim work package was evaluated (low importance). |
| [`IWP.Ready`](#iwpready) | `tl.core.IWP.Ready.v1` | An interim work package turned ready. |
| [`IWP.Revised`](#iwprevised) | `tl.core.IWP.Revised.v1` | Fields of an interim work package changed. |
| [`IWP.ScopeAdded`](#iwpscopeadded) | `tl.core.IWP.ScopeAdded.v1` | A record was added to the scope of an interim work package. |
| [`IWP.ScopeRemoved`](#iwpscoperemoved) | `tl.core.IWP.ScopeRemoved.v1` | A record was removed from the scope of an interim work package. |
| [`IWP.SignedOff`](#iwpsignedoff) | `tl.core.IWP.SignedOff.v1` | A role signed off an interim work package. |
| [`IWP.Split`](#iwpsplit) | `tl.core.IWP.Split.v1` | An interim work package was split into new ones. |
| [`IWP.Started`](#iwpstarted) | `tl.core.IWP.Started.v1` | Field work on an interim work package started. |
| [`IWPCloseout.Recorded`](#iwpcloseoutrecorded) | `tl.core.IWPCloseout.Recorded.v1` | The closeout of an interim work package was recorded. |
| [`Inbound.Applied`](#inboundapplied) | `tl.core.Inbound.Applied.v1` | A delivery was mapped and its commands ran (or, for a dry-run endpoint, were planned). |
| [`Inbound.Failed`](#inboundfailed) | `tl.core.Inbound.Failed.v1` | A delivery could not be applied; it is in the error queue until an admin retries it. |
| [`Inbound.Received`](#inboundreceived) | `tl.core.Inbound.Received.v1` | A signed POST was accepted and queued for mapping. |
| [`Inbound.Retried`](#inboundretried) | `tl.core.Inbound.Retried.v1` | An admin re-ran a failed delivery, optionally with a corrected payload. |
| [`InboundEndpoint.Created`](#inboundendpointcreated) | `tl.core.InboundEndpoint.Created.v1` | An inbound endpoint was created. |
| [`InboundEndpoint.Disabled`](#inboundendpointdisabled) | `tl.core.InboundEndpoint.Disabled.v1` | An endpoint stopped accepting deliveries; it answers 404. |
| [`InboundEndpoint.Enabled`](#inboundendpointenabled) | `tl.core.InboundEndpoint.Enabled.v1` | An endpoint started accepting deliveries. |
| [`InboundEndpoint.Revised`](#inboundendpointrevised) | `tl.core.InboundEndpoint.Revised.v1` | An endpoint was revised; the event carries the whole new definition (no secret). |
| [`InboundEndpoint.SecretRotated`](#inboundendpointsecretrotated) | `tl.core.InboundEndpoint.SecretRotated.v1` | A new secret was issued; the previous one keeps verifying until the overlap ends (at most 24 hours). |
| [`Inspection.Cancelled`](#inspectioncancelled) | `tl.core.Inspection.Cancelled.v1` | An inspection was cancelled. |
| [`Inspection.Planned`](#inspectionplanned) | `tl.core.Inspection.Planned.v1` | An inspection was planned. |
| [`Inspection.ResultRecorded`](#inspectionresultrecorded) | `tl.core.Inspection.ResultRecorded.v1` | The result of an inspection was recorded. |
| [`Inspection.Scheduled`](#inspectionscheduled) | `tl.core.Inspection.Scheduled.v1` | An inspection was scheduled or rescheduled. |
| [`Inspection.Verified`](#inspectionverified) | `tl.core.Inspection.Verified.v1` | A recorded inspection was verified by a controller. |
| [`Instrument.Calibrated`](#instrumentcalibrated) | `tl.core.Instrument.Calibrated.v1` | An instrument was calibrated. |
| [`Instrument.CalibrationFailed`](#instrumentcalibrationfailed) | `tl.core.Instrument.CalibrationFailed.v1` | An instrument failed calibration. |
| [`Instrument.Edited`](#instrumentedited) | `tl.core.Instrument.Edited.v1` | Fields of an instrument changed; null keeps the stored value. |
| [`Instrument.Registered`](#instrumentregistered) | `tl.core.Instrument.Registered.v1` | An instrument was registered. |
| [`Instrument.Retired`](#instrumentretired) | `tl.core.Instrument.Retired.v1` | An instrument was retired. |
| [`IntakeCode.Issued`](#intakecodeissued) | `tl.core.IntakeCode.Issued.v1` | An intake code was issued. |
| [`IntakeCode.Revoked`](#intakecoderevoked) | `tl.core.IntakeCode.Revoked.v1` | An intake code was revoked. |
| [`IntakeItem.Accepted`](#intakeitemaccepted) | `tl.core.IntakeItem.Accepted.v1` | An intake item was accepted as a command the template names. |
| [`IntakeItem.Purged`](#intakeitempurged) | `tl.core.IntakeItem.Purged.v1` | The body of an intake item was purged. |
| [`IntakeItem.Received`](#intakeitemreceived) | `tl.core.IntakeItem.Received.v1` | An intake submission was received. |
| [`IntakeItem.Rejected`](#intakeitemrejected) | `tl.core.IntakeItem.Rejected.v1` | An intake item was rejected. |
| [`IntegrationApp.Disabled`](#integrationappdisabled) | `tl.core.IntegrationApp.Disabled.v1` | An app was switched off: its endpoints answer 404 and its rules, actions and enrichers do nothing. |
| [`IntegrationApp.Enabled`](#integrationappenabled) | `tl.core.IntegrationApp.Enabled.v1` | An app was switched on: its endpoints, rules, actions and enrichers run again. |
| [`IntegrationApp.Registered`](#integrationappregistered) | `tl.core.IntegrationApp.Registered.v1` | An integration app was registered. |
| [`IntegrationApp.Revised`](#integrationapprevised) | `tl.core.IntegrationApp.Revised.v1` | An app's label, description or owner changed. |
| [`InventoryLocation.Defined`](#inventorylocationdefined) | `tl.core.InventoryLocation.Defined.v1` | A stock location was defined in the project's location tree. |
| [`InventoryLocation.Retired`](#inventorylocationretired) | `tl.core.InventoryLocation.Retired.v1` | A location was retired; the command is refused while stock is held there. |
| [`InventoryLocation.Revised`](#inventorylocationrevised) | `tl.core.InventoryLocation.Revised.v1` | A location was renamed or its kind changed; only the fields that changed are present. |
| [`Isolation.Applied`](#isolationapplied) | `tl.core.Isolation.Applied.v1` | An isolation was applied. |
| [`Isolation.Removed`](#isolationremoved) | `tl.core.Isolation.Removed.v1` | An isolation was removed. |
| [`Isolation.Verified`](#isolationverified) | `tl.core.Isolation.Verified.v1` | An applied isolation was verified by a controller. |
| [`Issue.Edited`](#issueedited) | `tl.core.Issue.Edited.v1` | Fields of an issue changed. |
| [`Issue.Raised`](#issueraised) | `tl.core.Issue.Raised.v1` | An issue was raised. |
| [`Issue.Voided`](#issuevoided) | `tl.core.Issue.Voided.v1` | An issue was voided. |
| [`Item.ClassSet`](#itemclassset) | `tl.core.Item.ClassSet.v1` | The class of an item was set (an act). |
| [`Item.Created`](#itemcreated) | `tl.core.Item.Created.v1` | An item was created (an act). |
| [`Item.ReconfigFlagged`](#itemreconfigflagged) | `tl.core.Item.ReconfigFlagged.v1` | The traveler of an item no longer matches its configuration inputs (a fact, written by the server). |
| [`Item.Revised`](#itemrevised) | `tl.core.Item.Revised.v1` | An item was revised (an act): the design revision label and the fields that changed, each as `[before, after]`. |
| [`Item.SampleSelected`](#itemsampleselected) | `tl.core.Item.SampleSelected.v1` | An item was selected for an examination (an act). |
| [`Item.Superseded`](#itemsuperseded) | `tl.core.Item.Superseded.v1` | An item was superseded by another (an act). |
| [`Item.Voided`](#itemvoided) | `tl.core.Item.Voided.v1` | An item was voided (an act). |
| [`ItemMaster.Defined`](#itemmasterdefined) | `tl.core.ItemMaster.Defined.v1` | An item was defined in the company item library. |
| [`ItemMaster.Retired`](#itemmasterretired) | `tl.core.ItemMaster.Retired.v1` | An item was retired from the library; projects keep their copies. |
| [`ItemMaster.Revised`](#itemmasterrevised) | `tl.core.ItemMaster.Revised.v1` | An item of the library was revised; only the fields that changed are present. |
| [`Link.Accepted`](#linkaccepted) | `tl.core.Link.Accepted.v1` | A suggested link was accepted and is now active. |
| [`Link.Added`](#linkadded) | `tl.core.Link.Added.v1` | A link between two records became active. |
| [`Link.Declined`](#linkdeclined) | `tl.core.Link.Declined.v1` | A suggested link was declined; it will not be suggested again. |
| [`Link.Flagged`](#linkflagged) | `tl.core.Link.Flagged.v1` | A link was flagged stale or broken. |
| [`Link.Repinned`](#linkrepinned) | `tl.core.Link.Repinned.v1` | The pin of a link was set to another revision. |
| [`Link.Retracted`](#linkretracted) | `tl.core.Link.Retracted.v1` | A link was retracted. |
| [`Link.Suggested`](#linksuggested) | `tl.core.Link.Suggested.v1` | A link was suggested and waits for a person to accept or decline. |
| [`Link.Verified`](#linkverified) | `tl.core.Link.Verified.v1` | A person verified an active link. |
| [`LoadRun.Bronzed`](#loadrunbronzed) | `tl.core.LoadRun.Bronzed.v1` | The rows were copied, as they are, to the lake bronze table of the system and table. |
| [`LoadRun.Compensated`](#loadruncompensated) | `tl.core.LoadRun.Compensated.v1` | The records the load created were taken back, by the ids the load recorded. |
| [`LoadRun.Extracted`](#loadrunextracted) | `tl.core.LoadRun.Extracted.v1` | The rows of the file were read in the resource envelope and stored. |
| [`LoadRun.Failed`](#loadrunfailed) | `tl.core.LoadRun.Failed.v1` | A stage failed; the run stays in its state and says why (fixed text, no value of the file). |
| [`LoadRun.Loaded`](#loadrunloaded) | `tl.core.LoadRun.Loaded.v1` | The load wrote records through the module commands, as one correlated batch. |
| [`LoadRun.Opened`](#loadrunopened) | `tl.core.LoadRun.Opened.v1` | A load run was opened for a file. |
| [`LoadRun.Planned`](#loadrunplanned) | `tl.core.LoadRun.Planned.v1` | The rows were mapped and a dry run counted what a load would do. |
| [`LoadRun.Profiled`](#loadrunprofiled) | `tl.core.LoadRun.Profiled.v1` | The rows were profiled: columns, value shapes, keys and repeats. |
| [`LoadRun.Reconciled`](#loadrunreconciled) | `tl.core.LoadRun.Reconciled.v1` | The load was compared with the file; the report is stored and registered as a document. |
| [`LoadRun.Voided`](#loadrunvoided) | `tl.core.LoadRun.Voided.v1` | The run was abandoned before it loaded anything. |
| [`MTO.Defined`](#mtodefined) | `tl.core.MTO.Defined.v1` | A material take-off was published from a derived document. |
| [`MTOLine.Assigned`](#mtolineassigned) | `tl.core.MTOLine.Assigned.v1` | A take-off line was assigned to a work package. |
| [`MTOLine.Defined`](#mtolinedefined) | `tl.core.MTOLine.Defined.v1` | One line of a take-off was published. |
| [`Model.Registered`](#modelregistered) | `tl.core.Model.Registered.v1` | A model was registered. |
| [`Model.Retired`](#modelretired) | `tl.core.Model.Retired.v1` | A model was taken out of use. |
| [`ModelRevision.Added`](#modelrevisionadded) | `tl.core.ModelRevision.Added.v1` | An external model got an address. |
| [`Numbering.Allocated`](#numberingallocated) | `tl.core.Numbering.Allocated.v1` | A number was allocated from a counter. |
| [`POLineRef.Defined`](#polinerefdefined) | `tl.core.POLineRef.Defined.v1` | A purchase order line was mirrored into the project. |
| [`POLineRef.Updated`](#polinerefupdated) | `tl.core.POLineRef.Updated.v1` | The mirror of a purchase order line changed; only the fields that changed are present. |
| [`PWPRef.Defined`](#pwprefdefined) | `tl.core.PWPRef.Defined.v1` | A procurement work package of the owner was recorded. |
| [`PWPRef.Updated`](#pwprefupdated) | `tl.core.PWPRef.Updated.v1` | The status, dates or constraint flag of a procurement package changed. |
| [`Party.ContactAdded`](#partycontactadded) | `tl.core.Party.ContactAdded.v1` | A contact was added to a party. |
| [`Party.ContactEnded`](#partycontactended) | `tl.core.Party.ContactEnded.v1` | A contact was ended. |
| [`Party.Defined`](#partydefined) | `tl.core.Party.Defined.v1` | A party was entered, with its first contacts. |
| [`Party.Retired`](#partyretired) | `tl.core.Party.Retired.v1` | A party was retired. |
| [`PathOfConstruction.Defined`](#pathofconstructiondefined) | `tl.core.PathOfConstruction.Defined.v1` | The path of construction was defined (version 1). |
| [`PathOfConstruction.Resequenced`](#pathofconstructionresequenced) | `tl.core.PathOfConstruction.Resequenced.v1` | A CWA was moved in the path; the event holds the full new list. |
| [`Permit.Approved`](#permitapproved) | `tl.core.Permit.Approved.v1` | A requested permit was approved by a controller. |
| [`Permit.Cancelled`](#permitcancelled) | `tl.core.Permit.Cancelled.v1` | A requested or approved permit was cancelled. |
| [`Permit.Closed`](#permitclosed) | `tl.core.Permit.Closed.v1` | The permit authority closed a handed-back permit. |
| [`Permit.HandedBack`](#permithandedback) | `tl.core.Permit.HandedBack.v1` | The holder handed the permit back with a note that the site is safe. |
| [`Permit.IsolationLinked`](#permitisolationlinked) | `tl.core.Permit.IsolationLinked.v1` | An isolation was linked to the permit. |
| [`Permit.IsolationUnlinked`](#permitisolationunlinked) | `tl.core.Permit.IsolationUnlinked.v1` | An isolation was unlinked from the permit. |
| [`Permit.Issued`](#permitissued) | `tl.core.Permit.Issued.v1` | An approved permit was issued and is Active. |
| [`Permit.Lapsed`](#permitlapsed) | `tl.core.Permit.Lapsed.v1` | The daily-and-shift job flagged an active permit whose validity passed (job only). |
| [`Permit.Rejected`](#permitrejected) | `tl.core.Permit.Rejected.v1` | A requested permit was rejected. |
| [`Permit.Requested`](#permitrequested) | `tl.core.Permit.Requested.v1` | A permit was asked for. |
| [`Permit.Resumed`](#permitresumed) | `tl.core.Permit.Resumed.v1` | A suspended permit was resumed by the permit authority. |
| [`Permit.Revalidated`](#permitrevalidated) | `tl.core.Permit.Revalidated.v1` | The holder confirmed conditions are unchanged for the next shift. |
| [`Permit.SignedOn`](#permitsignedon) | `tl.core.Permit.SignedOn.v1` | A person signed on to an Active permit for a shift (the person's own act, recorded and shown; it counts toward no guard). |
| [`Permit.Suspended`](#permitsuspended) | `tl.core.Permit.Suspended.v1` | An active permit was suspended (stop work). |
| [`ProcessingJob.Cancelled`](#processingjobcancelled) | `tl.core.ProcessingJob.Cancelled.v1` | A queued job was cancelled before a worker took it. |
| [`ProcessingJob.Defined`](#processingjobdefined) | `tl.core.ProcessingJob.Defined.v1` | A processing job was queued. |
| [`ProcessingJob.Failed`](#processingjobfailed) | `tl.core.ProcessingJob.Failed.v1` | The claimed attempt failed. |
| [`ProcessingJob.Started`](#processingjobstarted) | `tl.core.ProcessingJob.Started.v1` | A worker claimed a job (attempt n). |
| [`ProcessingJob.Succeeded`](#processingjobsucceeded) | `tl.core.ProcessingJob.Succeeded.v1` | The claimed attempt finished and its results were recorded. |
| [`ProjectItem.Defined`](#projectitemdefined) | `tl.core.ProjectItem.Defined.v1` | A library item was adopted into a project. |
| [`Proposal.Accepted`](#proposalaccepted) | `tl.core.Proposal.Accepted.v1` | A person accepted a proposal and its command ran in the same transaction. |
| [`Proposal.Created`](#proposalcreated) | `tl.core.Proposal.Created.v1` | An agent proposed a change. |
| [`Proposal.Failed`](#proposalfailed) | `tl.core.Proposal.Failed.v1` | A person accepted a proposal, but the command was refused (the record changed since, a guard failed). |
| [`Proposal.Rejected`](#proposalrejected) | `tl.core.Proposal.Rejected.v1` | A person rejected a proposal. |
| [`Pset.ValuesSet`](#psetvaluesset) | `tl.core.Pset.ValuesSet.v1` | Values of a property set were written on a record. |
| [`PunchItem.Cleared`](#punchitemcleared) | `tl.core.PunchItem.Cleared.v1` | A punch item was cleared by its assignee. |
| [`PunchItem.Edited`](#punchitemedited) | `tl.core.PunchItem.Edited.v1` | A punch item was edited; only the fields that changed are present. |
| [`PunchItem.Raised`](#punchitemraised) | `tl.core.PunchItem.Raised.v1` | A punch item was raised. |
| [`PunchItem.Reopened`](#punchitemreopened) | `tl.core.PunchItem.Reopened.v1` | A cleared or verified punch item was reopened by a controller. |
| [`PunchItem.Verified`](#punchitemverified) | `tl.core.PunchItem.Verified.v1` | A cleared punch item was verified by a controller. |
| [`PunchItem.Voided`](#punchitemvoided) | `tl.core.PunchItem.Voided.v1` | An open or cleared punch item was voided by a controller. |
| [`Receipt.Accepted`](#receiptaccepted) | `tl.core.Receipt.Accepted.v1` | The receipt was accepted; one stock lot exists per line. |
| [`Receipt.Defined`](#receiptdefined) | `tl.core.Receipt.Defined.v1` | A delivery was received (state Received). |
| [`Receipt.Inspected`](#receiptinspected) | `tl.core.Receipt.Inspected.v1` | The delivery was inspected (Received to Inspected). |
| [`Receipt.Rejected`](#receiptrejected) | `tl.core.Receipt.Rejected.v1` | The receipt was rejected; no stock was made. |
| [`Receipt.Revised`](#receiptrevised) | `tl.core.Receipt.Revised.v1` | A receipt was corrected while it was still Received; only the fields that changed are present. |
| [`Record.BodyStored`](#recordbodystored) | `tl.core.Record.BodyStored.v1` | The body of an object-backed record was stored as a content-addressed object. |
| [`Record.Corrected`](#recordcorrected) | `tl.core.Record.Corrected.v1` | A recorded value was corrected after the fact; history keeps the original. |
| [`Record.Created`](#recordcreated) | `tl.core.Record.Created.v1` | A record was created. |
| [`Record.Updated`](#recordupdated) | `tl.core.Record.Updated.v1` | One or more fields of a record changed. |
| [`Record.Voided`](#recordvoided) | `tl.core.Record.Voided.v1` | A record was voided. |
| [`Rendition.Defined`](#renditiondefined) | `tl.core.Rendition.Defined.v1` | A file was registered as a rendition of a revision. |
| [`Rendition.Superseded`](#renditionsuperseded) | `tl.core.Rendition.Superseded.v1` | A rendition was replaced by a newer one of the same kind on the same revision. |
| [`Requisition.Approved`](#requisitionapproved) | `tl.core.Requisition.Approved.v1` | A requisition was approved and its work order opened. |
| [`Requisition.Cancelled`](#requisitioncancelled) | `tl.core.Requisition.Cancelled.v1` | A requisition was cancelled by its requester or an approver. |
| [`Requisition.Fulfilled`](#requisitionfulfilled) | `tl.core.Requisition.Fulfilled.v1` | Stock was issued against a material requisition, in part or in full. |
| [`Requisition.Raised`](#requisitionraised) | `tl.core.Requisition.Raised.v1` | A requisition was raised. |
| [`Requisition.Rejected`](#requisitionrejected) | `tl.core.Requisition.Rejected.v1` | A requisition was rejected with a reason. |
| [`Requisition.Revised`](#requisitionrevised) | `tl.core.Requisition.Revised.v1` | Fields of a requisition changed while it was Requested. |
| [`ResponseClock.Cancelled`](#responseclockcancelled) | `tl.core.ResponseClock.Cancelled.v1` | The clock was cancelled: no answer is needed any more. |
| [`ResponseClock.Expired`](#responseclockexpired) | `tl.core.ResponseClock.Expired.v1` | The sweep found a running clock past its due date. |
| [`ResponseClock.Met`](#responseclockmet) | `tl.core.ResponseClock.Met.v1` | The clock was met: the answer came in time (or late; the date says which). |
| [`ResponseClock.Paused`](#responseclockpaused) | `tl.core.ResponseClock.Paused.v1` | A clock was paused; the days of the pause do not count. |
| [`ResponseClock.Restarted`](#responseclockrestarted) | `tl.core.ResponseClock.Restarted.v1` | A clock started its count again from a new day zero, with the same parameters. |
| [`ResponseClock.Resumed`](#responseclockresumed) | `tl.core.ResponseClock.Resumed.v1` | A paused clock ran again; the due date moved by the days of the pause. |
| [`ResponseClock.Started`](#responseclockstarted) | `tl.core.ResponseClock.Started.v1` | A response clock started. |
| [`ResponseClock.Warned`](#responseclockwarned) | `tl.core.ResponseClock.Warned.v1` | The sweep found a running clock at or inside a warning threshold smaller than the last one raised. |
| [`ReviewCycle.Closed`](#reviewcycleclosed) | `tl.core.ReviewCycle.Closed.v1` | A review cycle was closed with an overall outcome. |
| [`ReviewCycle.Defined`](#reviewcycledefined) | `tl.core.ReviewCycle.Defined.v1` | A review of a revision was opened with its reviewers. |
| [`ReviewCycle.OutcomeRecorded`](#reviewcycleoutcomerecorded) | `tl.core.ReviewCycle.OutcomeRecorded.v1` | A reviewer answered. |
| [`Revision.Defined`](#revisiondefined) | `tl.core.Revision.Defined.v1` | A revision of a document was created, as a draft. |
| [`Revision.Issued`](#revisionissued) | `tl.core.Revision.Issued.v1` | A revision was issued with an issue status; it is now current for its status class. |
| [`Revision.Superseded`](#revisionsuperseded) | `tl.core.Revision.Superseded.v1` | An issued revision stopped being current because a later one replaced it. |
| [`Rule.Blocked`](#ruleblocked) | `tl.core.Rule.Blocked.v1` | A matched event did not run the rule: the step was refused, the causation depth limit or a budget stopped it. |
| [`Rule.Created`](#rulecreated) | `tl.core.Rule.Created.v1` | A rule was created. |
| [`Rule.Disabled`](#ruledisabled) | `tl.core.Rule.Disabled.v1` | A rule was switched off. |
| [`Rule.Enabled`](#ruleenabled) | `tl.core.Rule.Enabled.v1` | A rule was switched on, from this event on. |
| [`Rule.Revised`](#rulerevised) | `tl.core.Rule.Revised.v1` | A rule was revised; the event carries the whole new rule. |
| [`Scaffold.Designed`](#scaffolddesigned) | `tl.core.Scaffold.Designed.v1` | The scaffold design was done. |
| [`Scaffold.DismantleStarted`](#scaffolddismantlestarted) | `tl.core.Scaffold.DismantleStarted.v1` | Dismantling began. |
| [`Scaffold.Erecting`](#scaffolderecting) | `tl.core.Scaffold.Erecting.v1` | Erection began; the first inspection falls due one interval later. |
| [`Scaffold.Inspected`](#scaffoldinspected) | `tl.core.Scaffold.Inspected.v1` | The scaffold was inspected and tagged; the inspection is the record `inspection_id`. |
| [`Scaffold.InspectionDue`](#scaffoldinspectiondue) | `tl.core.Scaffold.InspectionDue.v1` | The inspections-due job found the scaffold due or overdue (job only). |
| [`Scaffold.Modified`](#scaffoldmodified) | `tl.core.Scaffold.Modified.v1` | The scaffold is being modified (also after a failed inspection). |
| [`Scaffold.Registered`](#scaffoldregistered) | `tl.core.Scaffold.Registered.v1` | A scaffold was registered from an approved scaffold request. |
| [`Scaffold.Released`](#scaffoldreleased) | `tl.core.Scaffold.Released.v1` | The scaffold was released for use. |
| [`Scaffold.Removed`](#scaffoldremoved) | `tl.core.Scaffold.Removed.v1` | The scaffold was removed, or the request withdrawn before it stood. |
| [`ScanCode.Issued`](#scancodeissued) | `tl.core.ScanCode.Issued.v1` | A scan code was issued. |
| [`ScanCode.Revoked`](#scancoderevoked) | `tl.core.ScanCode.Revoked.v1` | A scan code was revoked. |
| [`Schedule.Defined`](#scheduledefined) | `tl.core.Schedule.Defined.v1` | A schedule was registered. |
| [`Schedule.OrphansChecked`](#scheduleorphanschecked) | `tl.core.Schedule.OrphansChecked.v1` | One run of the job that makes the links to a schedule's activities agree with its current snapshot (ADR-0015 section 5): activity references whose presence changed, links flagged stale (their activity is gone) and links restored (it came back). |
| [`Schedule.SnapshotPublished`](#schedulesnapshotpublished) | `tl.core.Schedule.SnapshotPublished.v1` | A snapshot became the schedule's current one. |
| [`ScheduleSnapshot.BuildFailed`](#schedulesnapshotbuildfailed) | `tl.core.ScheduleSnapshot.BuildFailed.v1` | A build attempt failed (a limit breach, a crash, a lease that ran out). |
| [`ScheduleSnapshot.BuildStarted`](#schedulesnapshotbuildstarted) | `tl.core.ScheduleSnapshot.BuildStarted.v1` | A worker claimed the build. |
| [`ScheduleSnapshot.Built`](#schedulesnapshotbuilt) | `tl.core.ScheduleSnapshot.Built.v1` | The file was read and passed the XER document schema; the typed rows were written. |
| [`ScheduleSnapshot.Defined`](#schedulesnapshotdefined) | `tl.core.ScheduleSnapshot.Defined.v1` | A snapshot was opened for a schedule; the XER file is attached next. |
| [`ScheduleSnapshot.MadeCurrent`](#schedulesnapshotmadecurrent) | `tl.core.ScheduleSnapshot.MadeCurrent.v1` | A snapshot was made the schedule's current one. |
| [`ScheduleSnapshot.Queued`](#schedulesnapshotqueued) | `tl.core.ScheduleSnapshot.Queued.v1` | The build of a snapshot was queued: the XER file is fixed. |
| [`ScheduleSnapshot.Rejected`](#schedulesnapshotrejected) | `tl.core.ScheduleSnapshot.Rejected.v1` | The file was read and is not a valid schedule snapshot (or could not be read): the snapshot is Invalid and no rows were written. |
| [`Schema.EffectiveChanged`](#schemaeffectivechanged) | `tl.core.Schema.EffectiveChanged.v1` | The effective schema of a scope changed. |
| [`SchemaPackage.Analysed`](#schemapackageanalysed) | `tl.core.SchemaPackage.Analysed.v1` | The classification and impact reports of the draft were made, for the content with the stated hash. |
| [`SchemaPackage.Approved`](#schemapackageapproved) | `tl.core.SchemaPackage.Approved.v1` | An administrator approved the package, having read the classification report with this digest. |
| [`SchemaPackage.ChangesRequested`](#schemapackagechangesrequested) | `tl.core.SchemaPackage.ChangesRequested.v1` | A reviewer sent the package back to Draft. |
| [`SchemaPackage.Deprecated`](#schemapackagedeprecated) | `tl.core.SchemaPackage.Deprecated.v1` | A published version was deprecated: projects that pinned it keep it, nobody can adopt it. |
| [`SchemaPackage.Drafted`](#schemapackagedrafted) | `tl.core.SchemaPackage.Drafted.v1` | A package version was drafted. |
| [`SchemaPackage.Published`](#schemapackagepublished) | `tl.core.SchemaPackage.Published.v1` | A schema package version was published. |
| [`SchemaPackage.Retired`](#schemapackageretired) | `tl.core.SchemaPackage.Retired.v1` | A deprecated version was retired: it is out of every effective schema. |
| [`SchemaPackage.Revised`](#schemapackagerevised) | `tl.core.SchemaPackage.Revised.v1` | The author changed the content of a draft. |
| [`SchemaPackage.Submitted`](#schemapackagesubmitted) | `tl.core.SchemaPackage.Submitted.v1` | The author sent the package to review. |
| [`Scope.Added`](#scopeadded) | `tl.core.Scope.Added.v1` | A scope was added to a model. |
| [`Scope.Retired`](#scoperetired) | `tl.core.Scope.Retired.v1` | A scope was taken out of use. |
| [`ScopeItem.Created`](#scopeitemcreated) | `tl.core.ScopeItem.Created.v1` | A scope item was created. |
| [`ScopeItem.Revised`](#scopeitemrevised) | `tl.core.ScopeItem.Revised.v1` | Fields of a scope item changed. |
| [`Setting.Changed`](#settingchanged) | `tl.core.Setting.Changed.v1` | One key was set, or reset to what the layer above gives, at one layer. |
| [`Setting.Locked`](#settinglocked) | `tl.core.Setting.Locked.v1` | The company locked a key for its projects, unlocked it, or changed the bounds projects must keep to. |
| [`Standard.Closed`](#standardclosed) | `tl.core.Standard.Closed.v1` | A registry entry was superseded by another or retired; it stays resolvable for history. |
| [`Standard.Defined`](#standarddefined) | `tl.core.Standard.Defined.v1` | A registry entry (a code list, a mnemonic or a numbering pattern) was defined. |
| [`Step.Added`](#stepadded) | `tl.core.Step.Added.v1` | An attempt of a step was added, or a step the traveler left out was included. |
| [`Step.ConfirmRefused`](#stepconfirmrefused) | `tl.core.Step.ConfirmRefused.v1` | A controller refused to confirm a recorded step; the attempt fails and the next opens. |
| [`Step.Confirmed`](#stepconfirmed) | `tl.core.Step.Confirmed.v1` | A recorded step was confirmed by a controller. |
| [`Step.Held`](#stepheld) | `tl.core.Step.Held.v1` | A step was held (a tightening act): no one may record it until the hold is lifted. |
| [`Step.HoldLifted`](#stepholdlifted) | `tl.core.Step.HoldLifted.v1` | A hold on a step was lifted. |
| [`Step.Recorded`](#steprecorded) | `tl.core.Step.Recorded.v1` | A step was done: a fact, written under the actor session. |
| [`Step.Waived`](#stepwaived) | `tl.core.Step.Waived.v1` | A step was waived: it needs no work and earns no credit. |
| [`StockLot.Defined`](#stocklotdefined) | `tl.core.StockLot.Defined.v1` | A stock lot was made for one line of an accepted receipt. |
| [`StockLot.Moved`](#stocklotmoved) | `tl.core.StockLot.Moved.v1` | Stock moved: one movement of a lot. |
| [`Submission.Accepted`](#submissionaccepted) | `tl.core.Submission.Accepted.v1` | A submitted form was accepted by a controller. |
| [`Submission.DraftDiscarded`](#submissiondraftdiscarded) | `tl.core.Submission.DraftDiscarded.v1` | A draft submission was discarded. |
| [`Submission.DraftSaved`](#submissiondraftsaved) | `tl.core.Submission.DraftSaved.v1` | A draft of a submission was saved. |
| [`Submission.Returned`](#submissionreturned) | `tl.core.Submission.Returned.v1` | A submitted form was returned to its author by a controller. |
| [`Submission.Submitted`](#submissionsubmitted) | `tl.core.Submission.Submitted.v1` | A submission was submitted. |
| [`Submission.Voided`](#submissionvoided) | `tl.core.Submission.Voided.v1` | A submitted, accepted or returned form was voided by a controller. |
| [`System.CertificateWithdrawn`](#systemcertificatewithdrawn) | `tl.core.System.CertificateWithdrawn.v1` | A signature of a subsystem was withdrawn; the step has a new attempt. |
| [`System.Created`](#systemcreated) | `tl.core.System.Created.v1` | A system or subsystem was created. |
| [`Tag.Defined`](#tagdefined) | `tl.core.Tag.Defined.v1` | A tag was created, with its number parsed into segments and its class. |
| [`Tag.Reclassified`](#tagreclassified) | `tl.core.Tag.Reclassified.v1` | A tag moved to another class; the new class may bind other property sets. |
| [`Tag.Superseded`](#tagsuperseded) | `tl.core.Tag.Superseded.v1` | A tag was replaced by one or more others (a rename, a split or a merge); it stays in the ledger as history. |
| [`TagClass.Closed`](#tagclassclosed) | `tl.core.TagClass.Closed.v1` | A tag class was retired; tags already of that class keep it. |
| [`TagClass.Defined`](#tagclassdefined) | `tl.core.TagClass.Defined.v1` | A tag class was defined. |
| [`TagClass.Revised`](#tagclassrevised) | `tl.core.TagClass.Revised.v1` | A tag class changed. |
| [`Technical.Answered`](#technicalanswered) | `tl.core.Technical.Answered.v1` | The answer to a Technical item was recorded, with the answerer's statement on cost and schedule. |
| [`Technical.Defined`](#technicaldefined) | `tl.core.Technical.Defined.v1` | A Technical item (RFI, technical query or deviation request) was raised. |
| [`Technical.Reissued`](#technicalreissued) | `tl.core.Technical.Reissued.v1` | A rejected Technical item went back to internal review to be issued again. |
| [`Technical.Reviewed`](#technicalreviewed) | `tl.core.Technical.Reviewed.v1` | The raiser accepted or rejected the answer. |
| [`Technical.Updated`](#technicalupdated) | `tl.core.Technical.Updated.v1` | The domain fields of a Technical item that is a draft or in internal review changed. |
| [`Template.Created`](#templatecreated) | `tl.core.Template.Created.v1` | A form template was created as a draft. |
| [`Template.Edited`](#templateedited) | `tl.core.Template.Edited.v1` | A draft template was edited; only the fields that changed are present. |
| [`Template.Published`](#templatepublished) | `tl.core.Template.Published.v1` | A draft template was published; its content hash is fixed. |
| [`Template.Retired`](#templateretired) | `tl.core.Template.Retired.v1` | A draft or published template was retired. |
| [`Thread.Dispatched`](#threaddispatched) | `tl.core.Thread.Dispatched.v1` | A slash command in a thread was confirmed and its commands ran, in the same transaction as the message of kind `dispatch` that carries the command line. |
| [`Thread.MessageEdited`](#threadmessageedited) | `tl.core.Thread.MessageEdited.v1` | The author replaced the body of a message. |
| [`Thread.MessagePosted`](#threadmessageposted) | `tl.core.Thread.MessagePosted.v1` | A message was posted in a record thread. |
| [`Thread.MessageRetracted`](#threadmessageretracted) | `tl.core.Thread.MessageRetracted.v1` | The author retracted a message. |
| [`Transmittal.Defined`](#transmittaldefined) | `tl.core.Transmittal.Defined.v1` | A transmittal was drafted with the revisions it carries and its recipients. |
| [`Transmittal.Issued`](#transmittalissued) | `tl.core.Transmittal.Issued.v1` | A transmittal was issued to its recipients. |
| [`Transmittal.ResponseRecorded`](#transmittalresponserecorded) | `tl.core.Transmittal.ResponseRecorded.v1` | The recipients answered a transmittal. |
| [`Traveler.Created`](#travelercreated) | `tl.core.Traveler.Created.v1` | A traveler was created. |
| [`Traveler.LocationSet`](#travelerlocationset) | `tl.core.Traveler.LocationSet.v1` | Where the carried thing is, said by a person. |
| [`Traveler.Reconfigured`](#travelerreconfigured) | `tl.core.Traveler.Reconfigured.v1` | A traveler was moved to another version of its route and to the values its subject has now. |
| [`Traveler.Voided`](#travelervoided) | `tl.core.Traveler.Voided.v1` | A traveler was voided. |
| [`TypeRegistration.Deprecated`](#typeregistrationdeprecated) | `tl.core.TypeRegistration.Deprecated.v1` | The owner retired a version. |
| [`TypeRegistration.Quarantined`](#typeregistrationquarantined) | `tl.core.TypeRegistration.Quarantined.v1` | A type package failed validation, or its files changed under a version that is already registered. |
| [`TypeRegistration.Registered`](#typeregistrationregistered) | `tl.core.TypeRegistration.Registered.v1` | A type package validated and was registered. |
| [`Viewpoint.Recorded`](#viewpointrecorded) | `tl.core.Viewpoint.Recorded.v1` | A viewpoint was saved. |
| [`WBSNode.BudgetRolledUp`](#wbsnodebudgetrolledup) | `tl.core.WBSNode.BudgetRolledUp.v1` | The rollup job found a new budget figure for a node. |
| [`WBSNode.CostCodesMapped`](#wbsnodecostcodesmapped) | `tl.core.WBSNode.CostCodesMapped.v1` | The cost code allocation of a leaf node was replaced. |
| [`WBSNode.Defined`](#wbsnodedefined) | `tl.core.WBSNode.Defined.v1` | A WBS node was defined. |
| [`WBSNode.Reinstated`](#wbsnodereinstated) | `tl.core.WBSNode.Reinstated.v1` | A retired WBS node was reinstated (a reload after a compensated load). |
| [`WBSNode.Retired`](#wbsnoderetired) | `tl.core.WBSNode.Retired.v1` | A WBS node was retired. |
| [`WBSNode.Revised`](#wbsnoderevised) | `tl.core.WBSNode.Revised.v1` | A WBS node was renamed, moved or re-ordered. |
| [`Waiver.Approved`](#waiverapproved) | `tl.core.Waiver.Approved.v1` | An administrator approved the waiver; the effective schema of the project changes. |
| [`Waiver.Requested`](#waiverrequested) | `tl.core.Waiver.Requested.v1` | Someone asked to relax one property for a project until a date. |
| [`Waiver.Revoked`](#waiverrevoked) | `tl.core.Waiver.Revoked.v1` | An administrator revoked the waiver (or refused a request). |
| [`WebhookSubscription.Created`](#webhooksubscriptioncreated) | `tl.core.WebhookSubscription.Created.v1` | A webhook subscription was created. |
| [`WebhookSubscription.Disabled`](#webhooksubscriptiondisabled) | `tl.core.WebhookSubscription.Disabled.v1` | A subscription stopped receiving events. |
| [`WebhookSubscription.Enabled`](#webhooksubscriptionenabled) | `tl.core.WebhookSubscription.Enabled.v1` | A disabled subscription started receiving events again, from this event on. |
| [`WebhookSubscription.SecretRotated`](#webhooksubscriptionsecretrotated) | `tl.core.WebhookSubscription.SecretRotated.v1` | A new signing secret was issued; the previous one keeps signing until the overlap ends. |
| [`WebhookSubscription.Updated`](#webhooksubscriptionupdated) | `tl.core.WebhookSubscription.Updated.v1` | A subscription's name, target, filter or payload mode changed. |
| [`WeeklyPlan.Closed`](#weeklyplanclosed) | `tl.core.WeeklyPlan.Closed.v1` | The weekly plan was closed with its percent plan complete. |
| [`WeeklyPlan.IwpCommitted`](#weeklyplaniwpcommitted) | `tl.core.WeeklyPlan.IwpCommitted.v1` | A foreman committed an interim work package to the week. |
| [`WeeklyPlan.Opened`](#weeklyplanopened) | `tl.core.WeeklyPlan.Opened.v1` | A weekly plan was opened for a project week. |
| [`WeeklyPlan.OutcomeRecorded`](#weeklyplanoutcomerecorded) | `tl.core.WeeklyPlan.OutcomeRecorded.v1` | The outcome of one commitment was recorded: done, or missed with a reason. |
| [`WorkOrder.Assigned`](#workorderassigned) | `tl.core.WorkOrder.Assigned.v1` | A work order was assigned. |
| [`WorkOrder.Closed`](#workorderclosed) | `tl.core.WorkOrder.Closed.v1` | A completed work order was closed. |
| [`WorkOrder.Completed`](#workordercompleted) | `tl.core.WorkOrder.Completed.v1` | Work on a work order was completed. |
| [`WorkOrder.Opened`](#workorderopened) | `tl.core.WorkOrder.Opened.v1` | A work order was opened by an approval. |
| [`WorkOrder.Scheduled`](#workorderscheduled) | `tl.core.WorkOrder.Scheduled.v1` | A work order was scheduled. |
| [`WorkOrder.Started`](#workorderstarted) | `tl.core.WorkOrder.Started.v1` | Work on a work order started. |
| [`Workflow.Transitioned`](#workflowtransitioned) | `tl.core.Workflow.Transitioned.v1` | A record moved from one workflow state to another. |

## Account.Created

An account was created. A password, if any, is held outside the ledger. Internal: never delivered to webhooks.

- CloudEvents type: `tl.core.Account.Created.v1`
- Ledger payload class: `AccountCreatedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `account_id` | string | yes | Account id. |
| `display_name` | string | yes | Name shown in lists. |
| `kind` | string | yes | person, agent or sim. |
| `roles` | any | yes |  |
| `username` | string | yes | Normalised username. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "account_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PA",
      "display_name": "Demo User",
      "kind": "person",
      "roles": [
        "admin"
      ],
      "username": "demo"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Account.Created/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Account.Created.v1"
}
```

## Account.Disabled

An account was disabled: it cannot sign in and its sessions and agent tokens stop working. Internal: never delivered to webhooks.

- CloudEvents type: `tl.core.Account.Disabled.v1`
- Ledger payload class: `AccountDisabledPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `account_id` | string | yes | Account id. |
| `reason` | string or null | no | Why it was disabled. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "account_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PA",
      "reason": "left the project"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Account.Disabled/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Account.Disabled.v1"
}
```

## Account.Enabled

A disabled account was enabled again. Internal: never delivered to webhooks.

- CloudEvents type: `tl.core.Account.Enabled.v1`
- Ledger payload class: `AccountEnabledPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `account_id` | string | yes | Account id. |
| `reason` | string or null | no | Why it was enabled. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "account_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PA",
      "reason": "returned"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Account.Enabled/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Account.Enabled.v1"
}
```

## Account.ModuleRoleGranted

A module role was granted to an account on a project and module. Internal: never delivered to webhooks.

- CloudEvents type: `tl.core.Account.ModuleRoleGranted.v1`
- Ledger payload class: `AccountModuleRoleGrantedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `account_id` | string | yes | Account id. |
| `module` | string | yes | A module name, or `*` for every module of the project. |
| `project` | string | yes | `project:<id>`, or `company` for a module that declares company roles. |
| `reason` | string | yes | Why the role was granted. |
| `role` | string | yes | A role of the module role table. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "account_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PA",
      "module": "documents",
      "project": "project:P1",
      "reason": "takes over document control",
      "role": "superuser"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Account.ModuleRoleGranted/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Account.ModuleRoleGranted.v1"
}
```

## Account.ModuleRoleRevoked

A module role was revoked from an account on a project and module. Internal: never delivered to webhooks.

- CloudEvents type: `tl.core.Account.ModuleRoleRevoked.v1`
- Ledger payload class: `AccountModuleRoleRevokedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `account_id` | string | yes | Account id. |
| `module` | string | yes | A module name, or `*` for every module of the project. |
| `project` | string | yes | `project:<id>`, or `company` for a module that declares company roles. |
| `reason` | string | yes | Why the role was revoked. |
| `role` | string | yes | A role of the module role table. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "account_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PA",
      "module": "documents",
      "project": "project:P1",
      "reason": "takes over document control",
      "role": "superuser"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Account.ModuleRoleRevoked/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Account.ModuleRoleRevoked.v1"
}
```

## Account.PasswordChanged

The password of an account was set or changed. The event records that it happened, never the password or its hash. Internal: never delivered to webhooks.

- CloudEvents type: `tl.core.Account.PasswordChanged.v1`
- Ledger payload class: `AccountPasswordChangedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `account_id` | string | yes | Account id. |
| `by` | string | yes | Actor that changed it. |
| `forced` | boolean | yes | True for an admin reset or a bootstrap, false for the person changing their own. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "account_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PA",
      "by": "user:demo",
      "forced": true
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Account.PasswordChanged/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Account.PasswordChanged.v1"
}
```

## Account.RolesSet

The roles of an account were replaced. Internal: never delivered to webhooks.

- CloudEvents type: `tl.core.Account.RolesSet.v1`
- Ledger payload class: `AccountRolesSetPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `account_id` | string | yes | Account id. |
| `reason` | string or null | no | Why the roles changed. |
| `roles` | any | yes |  |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "account_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PA",
      "reason": "promoted to run the admin module",
      "roles": [
        "admin",
        "user"
      ]
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Account.RolesSet/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Account.RolesSet.v1"
}
```

## Action.Completed

The executor finished the action.

- CloudEvents type: `tl.core.Action.Completed.v1`
- Ledger payload class: `ActionCompletedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `attempt` | integer | yes | Attempt number. |
| `http_status` | integer or null | no | HTTP status of a webhook action. |
| `invocation_id` | string | yes | Invocation id. |
| `result` | any | no | The executor's bounded JSON result. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "attempt": 1,
      "http_status": 200,
      "invocation_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "result": {
        "accepted": true
      }
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Action.Completed/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Action.Completed.v1"
}
```

## Action.Failed

The action failed for good (not retried any more).

- CloudEvents type: `tl.core.Action.Failed.v1`
- Ledger payload class: `ActionFailedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `attempt` | integer | yes | Attempt number. |
| `http_status` | integer or null | no | HTTP status of a webhook action. |
| `invocation_id` | string | yes | Invocation id. |
| `problems` | any | yes |  |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "attempt": 3,
      "http_status": 503,
      "invocation_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "problems": [
        {
          "code": "http_error",
          "message": "The receiver answered 503."
        }
      ]
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Action.Failed/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Action.Failed.v1"
}
```

## Action.Requested

An action was requested on records. The execution is queued as a job.

- CloudEvents type: `tl.core.Action.Requested.v1`
- Ledger payload class: `ActionRequestedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `action` | string | yes | Action name. |
| `action_version` | integer | yes | Definition version run. |
| `definition_id` | string | yes | Definition id. |
| `invocation_id` | string | yes | Invocation id. |
| `invoked_by` | string | yes | Who asked. |
| `parameters` | any | yes |  |
| `proposal_id` | string or null | no | The accepted proposal this came from, when the action requires approval. |
| `targets` | any | yes |  |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "action": "send_to_nde",
      "action_version": 1,
      "definition_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2",
      "invocation_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "invoked_by": "user:jsmith",
      "parameters": {
        "method": "RT"
      },
      "targets": [
        {
          "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P6",
          "key": "47-1234-W012",
          "record_type": "core.Record",
          "version": 3
        }
      ]
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Action.Requested/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Action.Requested.v1"
}
```

## Action.Running

A worker started an attempt.

- CloudEvents type: `tl.core.Action.Running.v1`
- Ledger payload class: `ActionRunningPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `attempt` | integer | yes | Attempt number, from 1. |
| `invocation_id` | string | yes | Invocation id. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "attempt": 1,
      "invocation_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P5"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Action.Running/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Action.Running.v1"
}
```

## ActionDefinition.Defined

An action was defined (version 1). A webhook action's signing secret is held outside the ledger.

- CloudEvents type: `tl.core.ActionDefinition.Defined.v1`
- Ledger payload class: `ActionDefinitionDefinedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `access` | string | yes | user, controller or admin. |
| `applies_to` | any | yes |  |
| `definition_id` | string | yes | Definition id. |
| `description` | string or null | no | Description. |
| `enabled` | boolean or null | no | Whether it can be invoked. |
| `executor` | string | yes | job or webhook. |
| `executor_config` | any | yes |  |
| `integration_app` | string or null | no | Integration app name. |
| `label` | string | yes | Label. |
| `name` | string | yes | Action name (slug). |
| `owner` | string | yes | Owner actor. |
| `parameters` | any | yes |  |
| `requires_approval` | boolean or null | no | Whether an invocation waits for a second person. |
| `result_handling` | any | yes |  |
| `secret_id` | string or null | no | Id of the first signing secret of a webhook action (not the secret). |
| `side_effect_class` | string | yes | read, propose, write or external. |
| `version` | integer | yes | Definition version. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "access": "user",
      "applies_to": {
        "condition": null,
        "record_types": [
          "core.Record"
        ]
      },
      "definition_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2",
      "description": "Send an inspection request to the NDE contractor",
      "enabled": true,
      "executor": "webhook",
      "executor_config": {
        "kind": "webhook",
        "timeout_s": 10.0,
        "url": "https://nde.example.net/hooks/request"
      },
      "integration_app": "acme-nde",
      "label": "Send to NDE",
      "name": "send_to_nde",
      "owner": "user:jsmith",
      "parameters": [
        {
          "choices": [
            "RT",
            "UT"
          ],
          "kind": "string",
          "label": "Method",
          "max_length": null,
          "name": "method",
          "required": true
        }
      ],
      "requires_approval": false,
      "result_handling": [
        "store"
      ],
      "secret_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P3",
      "side_effect_class": "external",
      "version": 1
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/ActionDefinition.Defined/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.ActionDefinition.Defined.v1"
}
```

## ActionDefinition.Retired

An action was retired: it can no longer be invoked; its invocations stay readable.

- CloudEvents type: `tl.core.ActionDefinition.Retired.v1`
- Ledger payload class: `ActionDefinitionRetiredPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `definition_id` | string | yes | Definition id. |
| `reason` | string | yes | Why. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "definition_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2",
      "reason": "replaced by send_to_nde_v2"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/ActionDefinition.Retired/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.ActionDefinition.Retired.v1"
}
```

## ActionDefinition.Revised

An action was revised; the event carries the whole new definition and the row is replaced.

- CloudEvents type: `tl.core.ActionDefinition.Revised.v1`
- Ledger payload class: `ActionDefinitionRevisedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `definition` | any | yes |  |
| `definition_id` | string | yes | Definition id. |
| `reason` | string | yes | Why. |
| `version` | integer | yes | The new definition version. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "definition": {
        "label": "Send to NDE contractor",
        "name": "send_to_nde",
        "version": 2
      },
      "definition_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2",
      "reason": "label",
      "version": 2
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/ActionDefinition.Revised/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.ActionDefinition.Revised.v1"
}
```

## ActionDefinition.SecretRotated

A new signing secret was issued for a webhook action; the previous one keeps verifying until the overlap ends.

- CloudEvents type: `tl.core.ActionDefinition.SecretRotated.v1`
- Ledger payload class: `ActionDefinitionSecretRotatedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `definition_id` | string | yes | Definition id. |
| `previous_expires_at` | string or null | no | ISO-8601 time when the previous secret stops. |
| `previous_secret_id` | string or null | no | Id of the secret being replaced. |
| `secret_id` | string | yes | Id of the new secret (not the secret). |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "definition_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2",
      "previous_expires_at": "2026-10-18T03:14:07.000000Z",
      "previous_secret_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P3",
      "secret_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P4"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/ActionDefinition.SecretRotated/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.ActionDefinition.SecretRotated.v1"
}
```

## ActivityRef.Defined

The first link to an activity made its reference.

- CloudEvents type: `tl.core.ActivityRef.Defined.v1`
- Ledger payload class: `ActivityRefDefinedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `activity_id` | string | yes | The P6 activity id. |
| `first_snapshot_id` | string | yes | The snapshot that had the activity. |
| `first_snapshot_number` | integer | yes | Its number. |
| `schedule_code` | string | yes | Its code. |
| `schedule_id` | string | yes | The schedule. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "activity_id": "A1230",
      "first_snapshot_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P6",
      "first_snapshot_number": 1,
      "schedule_code": "MAIN",
      "schedule_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P6"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/ActivityRef.Defined/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.ActivityRef.Defined.v1"
}
```

## ActivityRef.PresenceChanged

A publication found the activity gone from the schedule (present false) or back (present true).

- CloudEvents type: `tl.core.ActivityRef.PresenceChanged.v1`
- Ledger payload class: `ActivityRefPresencePayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `last_seen_number` | integer | yes | Its number. |
| `last_seen_snapshot_id` | string | yes | The latest published snapshot that had the activity. |
| `present` | boolean | yes | Whether the published snapshot has the activity. |
| `snapshot_id` | string | yes | The snapshot that was published. |
| `snapshot_number` | integer | yes | Its number. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "last_seen_number": 1,
      "last_seen_snapshot_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P6",
      "present": false,
      "snapshot_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P6",
      "snapshot_number": 2
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/ActivityRef.PresenceChanged/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.ActivityRef.PresenceChanged.v1"
}
```

## Adoption.Pinned

A project pinned a version of a company package. The record is created by the first pin.

- CloudEvents type: `tl.core.Adoption.Pinned.v1`
- Ledger payload class: `AdoptionPinnedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `adopted_by` | string | yes | The administrator that pinned it, or the publisher for an automatic pin. |
| `auto` | boolean or null | no | True when publication pinned it (an additive version, auto-adoption on). |
| `impact_sha256` | string or null | no | The SHA-256 of the project impact report the adopter saw, or null for an additive pin. |
| `package` | string | yes | The company package name. |
| `previous_version` | string or null | no | The version pinned before, or null. |
| `project` | string | yes | The project id. |
| `version` | string | yes | The pinned version. |
| `worst_class` | string or null | no | The worst class of the change from the previous version, or null for a first pin. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "adopted_by": "user:admin",
      "auto": false,
      "impact_sha256": null,
      "package": "co.acme.engineering",
      "previous_version": "3.2.0",
      "project": "P123",
      "version": "3.3.0",
      "worst_class": "additive"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Adoption.Pinned/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Adoption.Pinned.v1"
}
```

## Agent.Resumed

An admin resumed a stopped agent. Internal: never delivered to webhooks.

- CloudEvents type: `tl.core.Agent.Resumed.v1`
- Ledger payload class: `AgentResumedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `agent` | string | yes | The agent actor string, `agent:<name>`. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "agent": "agent:site-bot"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Agent.Resumed/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Agent.Resumed.v1"
}
```

## Agent.Stopped

An admin stopped an agent. New filings and accepts of its proposals are refused until `Agent.Resumed`. Internal: never delivered to webhooks.

- CloudEvents type: `tl.core.Agent.Stopped.v1`
- Ledger payload class: `AgentStoppedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `agent` | string | yes | The agent actor string, `agent:<name>`. |
| `reason` | string or null | no | Short reason, no record text. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "agent": "agent:site-bot",
      "reason": "filing the wrong packages"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Agent.Stopped/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Agent.Stopped.v1"
}
```

## AgentToken.Issued

An agent token was issued. The event holds its metadata; the token is shown once and stored only as a hash. Internal: never delivered to webhooks.

- CloudEvents type: `tl.core.AgentToken.Issued.v1`
- Ledger payload class: `AgentTokenIssuedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `account_id` | string | yes | The agent account. |
| `expires_at` | string or null | no | ISO-8601 time after which the token stops working; null for none. |
| `label` | string | yes | What the token is for. |
| `token_id` | string | yes | Token id. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "account_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PB",
      "expires_at": "2027-01-09T03:14:07.000000Z",
      "label": "triage assistant",
      "token_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PC"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/AgentToken.Issued/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.AgentToken.Issued.v1"
}
```

## AgentToken.Revoked

An agent token was revoked and no longer authenticates. Internal: never delivered to webhooks.

- CloudEvents type: `tl.core.AgentToken.Revoked.v1`
- Ledger payload class: `AgentTokenRevokedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `account_id` | string | yes | The agent account. |
| `reason` | string or null | no | Why it was revoked. |
| `token_id` | string | yes | Token id. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "account_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PB",
      "reason": "rotated",
      "token_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PC"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/AgentToken.Revoked/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.AgentToken.Revoked.v1"
}
```

## Assignment.Accepted

The assignee, or the crew's foreman, accepted the assignment. Stream type `assign.Assignment`.

- CloudEvents type: `tl.core.Assignment.Accepted.v1`
- Ledger payload class: `AssignmentAcceptedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `accepted_by` | string | yes | The account id of who accepted. |
| `at` | string | yes | When it happened. |
| `day` | string or null | no | The site's calendar day of `at`. |
| `feed_policy` | string | yes | Always `none`: an assignment makes no feed card. |
| `record_id` | string | yes | The assignment. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "accepted_by": "user:rob",
      "at": "2026-12-02T07:00:00Z",
      "day": "2026-12-02",
      "feed_policy": "none",
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Assignment.Accepted/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Assignment.Accepted.v1"
}
```

## Assignment.Cancelled

An offered, countered, accepted or done assignment was cancelled. Stream type `assign.Assignment`.

- CloudEvents type: `tl.core.Assignment.Cancelled.v1`
- Ledger payload class: `AssignmentCancelledPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `at` | string or null | no | When it happened in the field; absent means the recorded time. |
| `cancelled_by` | string | yes | The account id of who cancelled. |
| `day` | string or null | no | The site's calendar day of `at`. |
| `feed_policy` | string | yes | Always `none`: an assignment makes no feed card. |
| `reason` | string | yes | Why, at most 300 characters. |
| `record_id` | string | yes | The assignment. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "cancelled_by": "user:uma",
      "day": "2026-12-02",
      "feed_policy": "none",
      "reason": "Work moved",
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Assignment.Cancelled/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Assignment.Cancelled.v1"
}
```

## Assignment.Confirmed

A controller confirmed the assignment. Stream type `assign.Assignment`.

- CloudEvents type: `tl.core.Assignment.Confirmed.v1`
- Ledger payload class: `AssignmentConfirmedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `at` | string | yes | When it happened. |
| `confirmed_by` | string | yes | The account id of who confirmed. |
| `feed_policy` | string | yes | Always `none`: an assignment makes no feed card. |
| `record_id` | string | yes | The assignment. |
| `step_confirmations` | any | no | List of {traveler_id, step_key, attempt} confirmed with it, or null. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "at": "2026-12-03T08:00:00Z",
      "confirmed_by": "user:sue",
      "feed_policy": "none",
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2",
      "step_confirmations": [
        {
          "attempt": 1,
          "step_key": "fit",
          "traveler_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P3"
        }
      ]
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Assignment.Confirmed/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Assignment.Confirmed.v1"
}
```

## Assignment.CounterAnswered

The offerer, or a controller, accepted or rejected the proposed window. Stream type `assign.Assignment`.

- CloudEvents type: `tl.core.Assignment.CounterAnswered.v1`
- Ledger payload class: `AssignmentCounterAnsweredPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `accept` | boolean | yes | Whether the proposed window was accepted. |
| `answered_by` | string | yes | The account id of who answered. |
| `at` | string | yes | When it happened. |
| `day` | string or null | no | The site's calendar day of `at`. |
| `feed_policy` | string | yes | Always `none`: an assignment makes no feed card. |
| `record_id` | string | yes | The assignment. |
| `shift` | string or null | no | The shift in force after the answer, or null. |
| `window_end` | string | yes | Last day, YYYY-MM-DD. |
| `window_start` | string | yes | First day, YYYY-MM-DD. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "accept": true,
      "answered_by": "user:uma",
      "at": "2026-12-02T09:00:00Z",
      "day": "2026-12-02",
      "feed_policy": "none",
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2",
      "shift": "day",
      "window_end": "2026-12-05",
      "window_start": "2026-12-04"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Assignment.CounterAnswered/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Assignment.CounterAnswered.v1"
}
```

## Assignment.Countered

The assignee, or the crew's foreman, proposed another window. Stream type `assign.Assignment`.

- CloudEvents type: `tl.core.Assignment.Countered.v1`
- Ledger payload class: `AssignmentCounteredPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `at` | string | yes | When it happened. |
| `countered_by` | string | yes | The account id of who proposed it. |
| `feed_policy` | string | yes | Always `none`: an assignment makes no feed card. |
| `reason` | string | yes | Why, at most 300 characters. |
| `record_id` | string | yes | The assignment. |
| `shift` | string or null | no | The proposed shift, or null. |
| `window_end` | string | yes | Last day, YYYY-MM-DD. |
| `window_start` | string | yes | First day, YYYY-MM-DD. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "at": "2026-12-02T07:00:00Z",
      "countered_by": "user:rob",
      "feed_policy": "none",
      "reason": "Pour moved",
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2",
      "shift": null,
      "window_end": "2026-12-05",
      "window_start": "2026-12-04"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Assignment.Countered/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Assignment.Countered.v1"
}
```

## Assignment.Declined

The assignee, or the crew's foreman, declined the assignment. Stream type `assign.Assignment`.

- CloudEvents type: `tl.core.Assignment.Declined.v1`
- Ledger payload class: `AssignmentDeclinedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `at` | string | yes | When it happened. |
| `day` | string or null | no | The site's calendar day of `at`. |
| `declined_by` | string | yes | The account id of who declined. |
| `feed_policy` | string | yes | Always `none`: an assignment makes no feed card. |
| `reason` | string | yes | Why, at most 300 characters. |
| `record_id` | string | yes | The assignment. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "at": "2026-12-02T07:00:00Z",
      "day": "2026-12-02",
      "declined_by": "user:rob",
      "feed_policy": "none",
      "reason": "No crane",
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Assignment.Declined/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Assignment.Declined.v1"
}
```

## Assignment.Done

The assignee, or a member of the crew, marked the assignment done. Stream type `assign.Assignment`.

- CloudEvents type: `tl.core.Assignment.Done.v1`
- Ledger payload class: `AssignmentDonePayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `at` | string | yes | When it happened. |
| `day` | string or null | no | The site's calendar day of `at`. |
| `done_by` | string | yes | The account id of who reported it done. |
| `feed_policy` | string | yes | Always `none`: an assignment makes no feed card. |
| `record_id` | string | yes | The assignment. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "at": "2026-12-02T15:00:00Z",
      "day": "2026-12-02",
      "done_by": "user:rob",
      "feed_policy": "none",
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Assignment.Done/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Assignment.Done.v1"
}
```

## Assignment.Missed

The offerer, or a controller, marked the work missed after its window. Stream type `assign.Assignment`.

- CloudEvents type: `tl.core.Assignment.Missed.v1`
- Ledger payload class: `AssignmentMissedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `at` | string | yes | When it happened. |
| `day` | string or null | no | The site's calendar day of `at`. |
| `feed_policy` | string | yes | Always `none`: an assignment makes no feed card. |
| `missed_by` | string | yes | The account id of who marked it. |
| `reason` | string | yes | Why, at most 300 characters. |
| `record_id` | string | yes | The assignment. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "at": "2026-12-04T08:00:00Z",
      "day": "2026-12-04",
      "feed_policy": "none",
      "missed_by": "user:uma",
      "reason": "Nobody came",
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Assignment.Missed/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Assignment.Missed.v1"
}
```

## Assignment.Offered

An assignment was offered. Stream type `assign.Assignment`.

- CloudEvents type: `tl.core.Assignment.Offered.v1`
- Ledger payload class: `AssignmentOfferedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `assignee_id` | string | yes | The account id of the assignee, or the record id of the crew. |
| `assignee_kind` | string | yes | `person` or `crew`. |
| `at` | string or null | no | When it happened in the field; absent means the recorded time. |
| `feed_policy` | string | yes | Always `none`: an assignment makes no feed card. |
| `lines` | any | yes |  |
| `location_ref` | string or null | no | The location, or null. |
| `offered_by` | string | yes | Actor text of who offered it. |
| `place` | string or null | no | The work area in words, or null. |
| `reassigned_from` | string or null | no | The assignment this one replaces, or absent. |
| `record_id` | string | yes | The assignment. |
| `shift` | string or null | no | The shift, or null. |
| `traveler_id` | string or null | no | The traveler its step lines belong to, or null. |
| `window_end` | string | yes | Last day, YYYY-MM-DD. |
| `window_start` | string | yes | First day, YYYY-MM-DD. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "assignee_id": "user:rob",
      "assignee_kind": "person",
      "feed_policy": "none",
      "lines": [
        {
          "kind": "step",
          "step_key": "fit",
          "traveler_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P3"
        },
        {
          "kind": "work",
          "qty": "2",
          "text": "Clean up",
          "unit": "h"
        }
      ],
      "location_ref": null,
      "offered_by": "user:uma",
      "place": "Bay 4",
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2",
      "shift": "day",
      "traveler_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P3",
      "window_end": "2026-12-03",
      "window_start": "2026-12-02"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Assignment.Offered/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Assignment.Offered.v1"
}
```

## Assignment.OnSite

The assignee, or a member of the crew, said they are on site. Stream type `assign.Assignment`.

- CloudEvents type: `tl.core.Assignment.OnSite.v1`
- Ledger payload class: `AssignmentOnSitePayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `at` | string | yes | When it happened. |
| `day` | string or null | no | The site's calendar day of `at`. |
| `feed_policy` | string | yes | Always `none`: an assignment makes no feed card. |
| `marked_by` | string | yes | The account id of who reported it. |
| `record_id` | string | yes | The assignment. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "at": "2026-12-02T07:00:00Z",
      "day": "2026-12-02",
      "feed_policy": "none",
      "marked_by": "user:rob",
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Assignment.OnSite/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Assignment.OnSite.v1"
}
```

## Assignment.OnTheWay

The assignee, or a member of the crew, said the work is on the way. Stream type `assign.Assignment`.

- CloudEvents type: `tl.core.Assignment.OnTheWay.v1`
- Ledger payload class: `AssignmentOnTheWayPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `at` | string | yes | When it happened. |
| `day` | string or null | no | The site's calendar day of `at`. |
| `feed_policy` | string | yes | Always `none`: an assignment makes no feed card. |
| `marked_by` | string | yes | The account id of who reported it. |
| `record_id` | string | yes | The assignment. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "at": "2026-12-02T06:00:00Z",
      "day": "2026-12-02",
      "feed_policy": "none",
      "marked_by": "user:rob",
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Assignment.OnTheWay/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Assignment.OnTheWay.v1"
}
```

## Binding.Activated

The person proved the address; the binding is active. Stream type `channel.Binding`.

- CloudEvents type: `tl.core.Binding.Activated.v1`
- Ledger payload class: `BindingActivatedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `binding_id` | string | yes | The binding. It is the stream id. |
| `feed_policy` | string | yes | Always `none`: a channel event makes no feed card (the notice feed fallback is the notifier's own card). |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "binding_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6B1",
      "feed_policy": "none"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Binding.Activated/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Binding.Activated.v1"
}
```

## Binding.Created

A binding was created, pending proof of its address. Stream type `channel.Binding`.

- CloudEvents type: `tl.core.Binding.Created.v1`
- Ledger payload class: `BindingCreatedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `account` | string | yes | Actor text of the account, at most 64 characters. |
| `adapter` | string | yes | The adapter name. |
| `adapter_instance` | string | yes | The adapter instance. |
| `address_hash` | string | yes | HMAC-SHA256 of kind, instance and address, 64 lower case hex digits. |
| `address_kind` | string | yes | What the address is. |
| `binding_id` | string | yes | The binding. It is the stream id. |
| `feed_policy` | string | yes | Always `none`: a channel event makes no feed card (the notice feed fallback is the notifier's own card). |
| `hash_key_id` | integer or null | no | Which server key made `address_hash`, from 1; absent means key 1. Rotating the key writes a new id. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "account": "user:rgarcia",
      "adapter": "fake-sms",
      "adapter_instance": "01J9Z6Q4W3X2Y1V0T9S8R7Q6B2",
      "address_hash": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
      "address_kind": "phone_e164",
      "binding_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6B1",
      "feed_policy": "none"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Binding.Created/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Binding.Created.v1"
}
```

## Binding.Ended

The binding ended. Stream type `channel.Binding`.

- CloudEvents type: `tl.core.Binding.Ended.v1`
- Ledger payload class: `BindingEndedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `binding_id` | string | yes | The binding. It is the stream id. |
| `feed_policy` | string | yes | Always `none`: a channel event makes no feed card (the notice feed fallback is the notifier's own card). |
| `reason` | string or null | no | Why it ended (a short word such as `self`, `admin` or `idle`), at most 32 characters; null when not given. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "binding_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6B1",
      "feed_policy": "none",
      "reason": "self"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Binding.Ended/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Binding.Ended.v1"
}
```

## Binding.NoticesOnly

The binding became notices only: nothing that arrives acts as the person. Stream type `channel.Binding`.

- CloudEvents type: `tl.core.Binding.NoticesOnly.v1`
- Ledger payload class: `BindingNoticesOnlyPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `binding_id` | string | yes | The binding. It is the stream id. |
| `feed_policy` | string | yes | Always `none`: a channel event makes no feed card (the notice feed fallback is the notifier's own card). |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "binding_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6B1",
      "feed_policy": "none"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Binding.NoticesOnly/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Binding.NoticesOnly.v1"
}
```

## Binding.OptedIn

The person agreed to receive notices. Stream type `channel.Binding`.

- CloudEvents type: `tl.core.Binding.OptedIn.v1`
- Ledger payload class: `BindingOptedInPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `binding_id` | string | yes | The binding. It is the stream id. |
| `consent_version` | string | yes | Version of the consent text shown, at most 32 characters. |
| `feed_policy` | string | yes | Always `none`: a channel event makes no feed card (the notice feed fallback is the notifier's own card). |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "binding_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6B1",
      "consent_version": "v1",
      "feed_policy": "none"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Binding.OptedIn/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Binding.OptedIn.v1"
}
```

## Binding.OptedOut

The person opted out; nothing goes out after it. Stream type `channel.Binding`.

- CloudEvents type: `tl.core.Binding.OptedOut.v1`
- Ledger payload class: `BindingOptedOutPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `binding_id` | string | yes | The binding. It is the stream id. |
| `feed_policy` | string | yes | Always `none`: a channel event makes no feed card (the notice feed fallback is the notifier's own card). |
| `reason` | string | yes | Why: `word`, `press`, `blocked` or `web`. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "binding_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6B1",
      "feed_policy": "none",
      "reason": "word"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Binding.OptedOut/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Binding.OptedOut.v1"
}
```

## Binding.RelayOptedIn

The person agreed to have thread messages relayed to this address (ADR-0038 B). Stream type `channel.Binding`.

- CloudEvents type: `tl.core.Binding.RelayOptedIn.v1`
- Ledger payload class: `BindingRelayOptedInPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `binding_id` | string | yes | The binding. It is the stream id. |
| `feed_policy` | string | yes | Always `none`: a channel event makes no feed card (the notice feed fallback is the notifier's own card). |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "binding_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6B1",
      "feed_policy": "none"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Binding.RelayOptedIn/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Binding.RelayOptedIn.v1"
}
```

## Binding.RelayOptedOut

The person withdrew the relay opt-in. Stream type `channel.Binding`.

- CloudEvents type: `tl.core.Binding.RelayOptedOut.v1`
- Ledger payload class: `BindingRelayOptedOutPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `binding_id` | string | yes | The binding. It is the stream id. |
| `feed_policy` | string | yes | Always `none`: a channel event makes no feed card (the notice feed fallback is the notifier's own card). |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "binding_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6B1",
      "feed_policy": "none"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Binding.RelayOptedOut/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Binding.RelayOptedOut.v1"
}
```

## CWA.Defined

A construction work area was defined.

- CloudEvents type: `tl.core.CWA.Defined.v1`
- Ledger payload class: `CWADefinedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `code` | string | yes | The area code. |
| `location_text` | string or null | no | Where the area is, in words. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "code": "A1",
      "location_text": "North of the main rack"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/CWA.Defined/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.CWA.Defined.v1"
}
```

## CWA.Retired

An area was retired.

- CloudEvents type: `tl.core.CWA.Retired.v1`
- Ledger payload class: `CWARetiredPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `reason` | string | yes | Why the area was retired. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "reason": "Scope removed"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/CWA.Retired/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.CWA.Retired.v1"
}
```

## CWA.Revised

The name or location of an area changed.

- CloudEvents type: `tl.core.CWA.Revised.v1`
- Ledger payload class: `CWARevisedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `changes` | any | yes |  |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "changes": {
        "location_text": [
          null,
          "North of the main rack"
        ]
      }
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/CWA.Revised/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.CWA.Revised.v1"
}
```

## CWP.AllocatedToWbs

The WBS allocation of a package was replaced.

- CloudEvents type: `tl.core.CWP.AllocatedToWbs.v1`
- Ledger payload class: `CWPAllocatedToWbsPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `allocations` | any | yes |  |
| `feed_policy` | string | yes | The feed policy the handler fixed when it wrote the event; always "none" (no feed card). |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "allocations": [
        {
          "percent": "100.00",
          "wbs_code": "1.2.3",
          "wbs_node_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P7"
        }
      ],
      "feed_policy": "none"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/CWP.AllocatedToWbs/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.CWP.AllocatedToWbs.v1"
}
```

## CWP.Defined

A construction work package was created.

- CloudEvents type: `tl.core.CWP.Defined.v1`
- Ledger payload class: `CWPDefinedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `budget_hours` | string or null | no | Decimal text with one decimal, or null. |
| `contractor_text` | string or null | no | The contractor in words, or null. |
| `cwa_id` | string or null | no | The area, or null. |
| `discipline` | string | yes | Code of the code list `Discipline`. |
| `planned_finish` | string or null | no | YYYY-MM-DD, or null. |
| `planned_start` | string or null | no | YYYY-MM-DD, or null. |
| `quantities` | any | no | List of at most 50 `{commodity, qty, uom}` rows, or null. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "budget_hours": "1250.0",
      "contractor_text": "Acme Mechanical",
      "cwa_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P7",
      "discipline": "PIP",
      "planned_finish": "2026-12-18",
      "planned_start": "2026-11-02",
      "quantities": [
        {
          "commodity": "piping",
          "qty": "480.0",
          "uom": "m"
        }
      ]
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/CWP.Defined/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.CWP.Defined.v1"
}
```

## CWP.Released

A package was released for IWP development.

- CloudEvents type: `tl.core.CWP.Released.v1`
- Ledger payload class: `CWPReleasedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `by` | string | yes | The actor that released it (`user:<id>`). |
| `record_hash` | string | yes | SHA-256 of the package as released, hex. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "by": "user:01J9Z6Q4W3X2Y1V0T9S8R7Q6P1",
      "record_hash": "0000000000000000000000000000000000000000000000000000000000000000"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/CWP.Released/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.CWP.Released.v1"
}
```

## CWP.Revised

Fields of a construction work package changed.

- CloudEvents type: `tl.core.CWP.Revised.v1`
- Ledger payload class: `CWPRevisedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `changes` | any | yes |  |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "changes": {
        "budget_hours": [
          "1250.0",
          "1300.0"
        ]
      }
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/CWP.Revised/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.CWP.Revised.v1"
}
```

## Certification.Made

A person certified a published snapshot as a schedule of record. Written on the new record's stream (stream type `schedule.Certification`) with `Record.Created`. The only event of the record: a certification is never updated, withdrawn or superseded; the latest of a kind is read from the numbers. The certifier is the event's actor and the time is its recorded time.

- CloudEvents type: `tl.core.Certification.Made.v1`
- Ledger payload class: `CertificationMadePayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `at` | string or null | no | When it happened outside the system; absent means the recorded time (D19). |
| `data_date` | string or null | no | The snapshot's data date, or null. |
| `feed_policy` | string | yes | Always `none`: a certification makes no feed card. |
| `kind` | string | yes | One word of the setting schedule.certification_kinds, at most 32 characters. |
| `note` | string or null | no | Why or what, at most 500 characters, or null. |
| `number` | integer | yes | The certification's number in the schedule, 1 or more. |
| `record_id` | string | yes | The certification. |
| `schedule_id` | string | yes | The schedule. |
| `snapshot_id` | string | yes | The published snapshot that was certified. |
| `snapshot_number` | integer | yes | Its number. |
| `source_sha256` | string or null | no | SHA-256 of the snapshot's XER file, or null. |
| `typed_sha256` | string or null | no | SHA-256 of the snapshot's canonical typed rows, or null. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "data_date": "2026-10-12T08:00",
      "feed_policy": "none",
      "kind": "update",
      "note": null,
      "number": 2,
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2",
      "schedule_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P6",
      "snapshot_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P6",
      "snapshot_number": 3,
      "source_sha256": null,
      "typed_sha256": null
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Certification.Made/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Certification.Made.v1"
}
```

## Channel.DeliveryUpdated

The adapter reported a new status for a sent message. Stream type `channel.Binding`.

- CloudEvents type: `tl.core.Channel.DeliveryUpdated.v1`
- Ledger payload class: `ChannelDeliveryUpdatedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `adapter` | string | yes | The adapter name. |
| `binding_id` | string | yes | The binding. It is the stream id. |
| `body_mac` | string | yes | MAC of the body, 64 lower case hex digits; the body is never in the ledger. |
| `direction` | string | yes | Always `outbound`. |
| `feed_policy` | string | yes | Always `none`: a channel event makes no feed card (the notice feed fallback is the notifier's own card). |
| `message_id` | string | yes | The message. Its own id, never a record id. |
| `status` | string | yes | The new status. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "adapter": "fake-sms",
      "binding_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6B1",
      "body_mac": "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
      "direction": "outbound",
      "feed_policy": "none",
      "message_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6B3",
      "status": "delivered"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Channel.DeliveryUpdated/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Channel.DeliveryUpdated.v1"
}
```

## Channel.MessageReceived

A message arrived from a bound address. Ids, direction, adapter, body MAC and status only. Stream type `channel.Binding`.

- CloudEvents type: `tl.core.Channel.MessageReceived.v1`
- Ledger payload class: `ChannelMessageReceivedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `adapter` | string | yes | The adapter name. |
| `binding_id` | string | yes | The binding. It is the stream id. |
| `body_mac` | string | yes | MAC of the body, 64 lower case hex digits; the body is never in the ledger. |
| `channel_kind` | string | yes | The channel kind. |
| `direction` | string | yes | Always `inbound`. |
| `feed_policy` | string | yes | Always `none`: a channel event makes no feed card (the notice feed fallback is the notifier's own card). |
| `message_id` | string | yes | The message. Its own id, never a record id. |
| `status` | string | yes | `received`. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "adapter": "fake-sms",
      "binding_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6B1",
      "body_mac": "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
      "channel_kind": "sms",
      "direction": "inbound",
      "feed_policy": "none",
      "message_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6B3",
      "status": "received"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Channel.MessageReceived/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Channel.MessageReceived.v1"
}
```

## Channel.MessageSent

A message was handed to the adapter. The template id and class say what it was; the body is never in the ledger. `relay` is true for a relayed thread message (ADR-0038 B). Stream type `channel.Binding`.

- CloudEvents type: `tl.core.Channel.MessageSent.v1`
- Ledger payload class: `ChannelMessageSentPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `adapter` | string | yes | The adapter name. |
| `binding_id` | string | yes | The binding. It is the stream id. |
| `body_mac` | string | yes | MAC of the body, 64 lower case hex digits; the body is never in the ledger. |
| `channel_kind` | string | yes | The channel kind. |
| `direction` | string | yes | Always `outbound`. |
| `feed_policy` | string | yes | Always `none`: a channel event makes no feed card (the notice feed fallback is the notifier's own card). |
| `message_id` | string | yes | The message. Its own id, never a record id. |
| `notice_class` | string or null | no | The class of the notice (`safety`, `blocking`, `fyi`); null for a reply or a relay. |
| `notice_id` | string or null | no | The notice, when the message is one; null for a reply or a relay. |
| `relay` | boolean | yes | True for a relayed thread message. |
| `status` | string | yes | The status at send time, normally `sent`. |
| `template_id` | string | yes | The template, from the closed set in core. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "adapter": "fake-sms",
      "binding_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6B1",
      "body_mac": "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
      "channel_kind": "sms",
      "direction": "outbound",
      "feed_policy": "none",
      "message_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6B3",
      "notice_class": "blocking",
      "notice_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6B4",
      "relay": false,
      "status": "sent",
      "template_id": "notice.blocking"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Channel.MessageSent/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Channel.MessageSent.v1"
}
```

## Checklist.Created

A checklist was created. Stream type `quality.Checklist`.

- CloudEvents type: `tl.core.Checklist.Created.v1`
- Ledger payload class: `ChecklistCreatedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `at` | string or null | no | When it happened in the field; absent means the recorded time (D19). |
| `code` | string or null | no | The code a route step names the checklist by, or null. |
| `discipline` | string or null | no | Discipline, or null. |
| `feed_policy` | string | yes | Always `none`: no feed card. |
| `question_count` | integer or null | no | Number of questions. |
| `questions` | any | no | List of questions. |
| `record_id` | string | yes | The record. |
| `supersedes_id` | string or null | no | The checklist it replaces, or null. |
| `version` | integer or null | no | Version number. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "discipline": "piping",
      "feed_policy": "none",
      "question_count": 1,
      "questions": [
        {
          "id": "q1",
          "kind": "yesno",
          "required": true,
          "text": "Gauge fitted?"
        }
      ],
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2",
      "supersedes_id": null,
      "version": 1
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Checklist.Created/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Checklist.Created.v1"
}
```

## Checklist.Edited

A draft checklist was edited; only fields that changed are present. Stream type `quality.Checklist`.

- CloudEvents type: `tl.core.Checklist.Edited.v1`
- Ledger payload class: `ChecklistEditedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `at` | string or null | no | When it happened in the field; absent means the recorded time (D19). |
| `changes` | any | no | Object of field -> [old, new]. |
| `feed_policy` | string | yes | Always `none`: no feed card. |
| `record_id` | string | yes | The record. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "changes": {
        "discipline": [
          "piping",
          "civil"
        ]
      },
      "feed_policy": "none",
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Checklist.Edited/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Checklist.Edited.v1"
}
```

## Checklist.Published

A checklist was published. Stream type `quality.Checklist`.

- CloudEvents type: `tl.core.Checklist.Published.v1`
- Ledger payload class: `ChecklistPublishedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `at` | string or null | no | When it happened in the field; absent means the recorded time (D19). |
| `feed_policy` | string | yes | Always `none`: no feed card. |
| `published_on` | string or null | no | YYYY-MM-DD. |
| `record_id` | string | yes | The record. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "feed_policy": "none",
      "published_on": "2026-12-01",
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Checklist.Published/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Checklist.Published.v1"
}
```

## Checklist.Retired

A checklist was retired. Stream type `quality.Checklist`.

- CloudEvents type: `tl.core.Checklist.Retired.v1`
- Ledger payload class: `ChecklistRetiredPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `at` | string or null | no | When it happened in the field; absent means the recorded time (D19). |
| `feed_policy` | string | yes | Always `none`: no feed card. |
| `record_id` | string | yes | The record. |
| `retired_on` | string or null | no | YYYY-MM-DD. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "feed_policy": "none",
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2",
      "retired_on": "2026-12-09"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Checklist.Retired/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Checklist.Retired.v1"
}
```

## CodeValue.Closed

A code value was superseded by another or retired; it still resolves for old records.

- CloudEvents type: `tl.core.CodeValue.Closed.v1`
- Ledger payload class: `CodeValueClosedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `effective_to` | string or null | no | ISO date the value stops applying. |
| `lifecycle` | string | yes | superseded or retired. |
| `reason` | string | yes | Why. |
| `superseded_by` | string or null | no | Record id of the value that replaced this one. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "effective_to": null,
      "lifecycle": "retired",
      "reason": "No longer used on site",
      "superseded_by": null
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/CodeValue.Closed/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.CodeValue.Closed.v1"
}
```

## CodeValue.Defined

A value was added to a code list.

- CloudEvents type: `tl.core.CodeValue.Defined.v1`
- Ledger payload class: `CodeValueDefinedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `attributes` | any | no | List-specific content. |
| `code` | string | yes | The value's code. |
| `code_list` | string | yes | Code of the list. |
| `crosswalk` | string or null | no | The company code a project-added value maps to. |
| `edition` | string | yes | The standards edition that supplied the value. |
| `effective_from` | string or null | no | ISO date from which the value applies. |
| `effective_to` | string or null | no | ISO date after which it no longer applies. |
| `label` | string | yes | Display text. |
| `meaning` | string or null | no | IRI that says what the value means. |
| `origin` | string | yes | company or project. |
| `sort_order` | integer or null | no | Position in the list. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "attributes": {},
      "code": "PIP",
      "code_list": "Discipline",
      "crosswalk": null,
      "edition": "co.acme.standards@1.0.0",
      "effective_from": null,
      "effective_to": null,
      "label": "Piping",
      "meaning": null,
      "origin": "company",
      "sort_order": 10
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/CodeValue.Defined/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.CodeValue.Defined.v1"
}
```

## Commercial.Assessed

The other party assessed an issued Commercial item: agreed, disputed or partially agreed, with the value they assessed.

- CloudEvents type: `tl.core.Commercial.Assessed.v1`
- Ledger payload class: `CommercialAssessedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `assessed_on` | string | yes | ISO date of the assessment. |
| `assessed_value` | string or null | no | Decimal text, at most two places. |
| `date_reason` | string or null | no | Why the date is before the day it was recorded; null when it is that day. |
| `feed_policy` | string or null | no | full, minimal or none: what the feed shows (the domain's policy at the time). |
| `feed_text` | string or null | no | The line of the feed card when the policy is full or minimal. |
| `note` | string or null | no | The assessor's reasoning. |
| `status` | string | yes | agreed, disputed or partially_agreed. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "assessed_on": "2026-11-10",
      "assessed_value": "9000.00",
      "date_reason": null,
      "note": "Hours reduced",
      "status": "partially_agreed"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Commercial.Assessed/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Commercial.Assessed.v1"
}
```

## Commercial.Defined

A Commercial item (early warning, change notice, claim ...) was raised. It follows the `Correspondence.Defined` event of the same item in the same append and holds the domain data.

- CloudEvents type: `tl.core.Commercial.Defined.v1`
- Ledger payload class: `CommercialDefinedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `aware_on` | string or null | no | ISO date the contractor became aware; the time bar runs from it. |
| `contract_clause_id` | string or null | no | Record id of the contract clause the notice is given under. |
| `cost_code_impacts` | any | yes |  |
| `currency` | string or null | no | ISO 4217 code of every amount. |
| `derived_from_id` | string or null | no | Record id of the item this one was escalated from. |
| `entitlement_basis` | string or null | no | Why the contractor is entitled. |
| `estimated_hours` | string or null | no | Decimal text, at most one place. |
| `estimated_value` | string or null | no | Decimal text, at most two places. |
| `schedule_impact_days` | integer or null | no | Days of delay, negative for acceleration. |
| `schedule_impact_note` | string or null | no | The schedule impact in words. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "aware_on": "2026-10-20",
      "contract_clause_id": null,
      "cost_code_impacts": [
        {
          "amount": "12500.00",
          "cost_code": "2.3.1",
          "hours": null,
          "quantity": null,
          "uom": null
        }
      ],
      "currency": "USD",
      "derived_from_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "entitlement_basis": "Clause 20.1: instruction changing the routing",
      "estimated_hours": "240.5",
      "estimated_value": "12500.00",
      "schedule_impact_days": 3,
      "schedule_impact_note": "Piping spool S-14 is re-fabricated"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Commercial.Defined/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Commercial.Defined.v1"
}
```

## Commercial.Updated

The domain fields of a Commercial item that is not yet issued changed.

- CloudEvents type: `tl.core.Commercial.Updated.v1`
- Ledger payload class: `CommercialUpdatedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `changes` | any | yes |  |
| `reason` | string or null | no | Why it changed. |

### Sample delivered event

```json
{
  "data": {
    "changes": {
      "estimated_value": [
        "12500.00",
        "14000.00"
      ]
    },
    "detail": {
      "changes": {
        "estimated_value": [
          "12500.00",
          "14000.00"
        ]
      },
      "reason": null
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Commercial.Updated/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Commercial.Updated.v1"
}
```

## Constraint.Assigned

A constraint was assigned to an owner.

- CloudEvents type: `tl.core.Constraint.Assigned.v1`
- Ledger payload class: `ConstraintAssignedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `constraint_id` | string | yes | The constraint record. |
| `owner` | string | yes | Actor text `user:<name>`. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "constraint_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2",
      "owner": "user:ben"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Constraint.Assigned/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Constraint.Assigned.v1"
}
```

## Constraint.Cleared

A constraint was cleared. `suppress` is true when a person cleared a check-raised constraint (R-P2-11).

- CloudEvents type: `tl.core.Constraint.Cleared.v1`
- Ledger payload class: `ConstraintClearedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `cleared_at` | string | yes | World time it stopped holding things back (date or UTC timestamp text). |
| `cleared_by` | string | yes | The actor that cleared it. |
| `constraint_id` | string | yes | The constraint record. |
| `reason` | string | yes | Why it was cleared. |
| `resolved_by` | string or null | no | The record that resolved it, or null. |
| `suppress` | boolean | yes | True when the check result is suppressed. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "cleared_at": "2026-11-04T09:30:00Z",
      "cleared_by": "user:ana",
      "constraint_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2",
      "reason": "Spools delivered",
      "resolved_by": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P3",
      "suppress": false
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Constraint.Cleared/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Constraint.Cleared.v1"
}
```

## Constraint.Raised

A constraint was raised on a record. Carries the facts hash of a check raise (no column holds it).

- CloudEvents type: `tl.core.Constraint.Raised.v1`
- Ledger payload class: `ConstraintRaisedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `category` | string | yes | Code of the code list `ConstraintCategory`. |
| `check_name` | string or null | no | The check that raised it, or null. |
| `constraint_id` | string | yes | The constraint record. |
| `description` | string or null | no | What holds the subject back, or null. |
| `due_at` | string or null | no | World time it must be cleared by (date or UTC timestamp text), or null. |
| `effective_at` | string or null | no | World time it began to hold things back (date or UTC timestamp text), or null. |
| `facts_hash` | string or null | no | SHA-256 hex of the check facts, or null. |
| `owner` | string or null | no | Actor text `user:<name>`, or null. |
| `phase` | string | yes | The gated move, a lowercase code. |
| `severity` | string | yes | blocking or advisory. |
| `source` | string | yes | manual, check, rule, feed_hold or thread_hold. |
| `subject_id` | string | yes | The record held back. |
| `target_id` | string or null | no | The target record when target_kind is record, or null. |
| `target_kind` | string or null | no | record or reference, or null. |
| `target_ref_text` | string or null | no | Text of a plain reference, or null. |
| `target_ref_type` | string or null | no | Type of a plain reference, or null. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "category": "materials",
      "constraint_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2",
      "description": "Spools not delivered",
      "due_at": "2026-11-05",
      "owner": "user:ana",
      "phase": "ready",
      "severity": "blocking",
      "source": "manual",
      "subject_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P1",
      "target_kind": "reference",
      "target_ref_text": "PO-1042",
      "target_ref_type": "purchase_order"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Constraint.Raised/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Constraint.Raised.v1"
}
```

## Constraint.Withdrawn

A constraint was withdrawn (raised in error or no longer applies).

- CloudEvents type: `tl.core.Constraint.Withdrawn.v1`
- Ledger payload class: `ConstraintWithdrawnPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `constraint_id` | string | yes | The constraint record. |
| `reason` | string | yes | Why it was withdrawn. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "constraint_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2",
      "reason": "Raised on the wrong package"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Constraint.Withdrawn/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Constraint.Withdrawn.v1"
}
```

## ContractClause.Defined

A contract clause was entered.

- CloudEvents type: `tl.core.ContractClause.Defined.v1`
- Ledger payload class: `ContractClauseDefinedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `clause_number` | string | yes | The clause number. |
| `contract` | string | yes | The contract. |
| `contract_document_id` | string or null | no | Record id of the contract document. |
| `domains` | any | yes |  |
| `notice_requirements` | string or null | no | What the notice must contain. |
| `required_recipients` | any | yes |  |
| `service_method` | string or null | no | email, letter, portal or hand. |
| `time_bar_day_type` | string or null | no | calendar or working. |
| `time_bar_days` | integer or null | no | Days allowed; null when none. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "clause_number": "20.1",
      "contract": "MSA-2026",
      "contract_document_id": null,
      "domains": [
        "general"
      ],
      "notice_requirements": "State the event and the date it was noticed",
      "required_recipients": [
        "project_manager"
      ],
      "service_method": "letter",
      "time_bar_day_type": "calendar",
      "time_bar_days": 28
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/ContractClause.Defined/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.ContractClause.Defined.v1"
}
```

## ContractClause.Retired

A clause was retired; clocks that cited it keep their reference.

- CloudEvents type: `tl.core.ContractClause.Retired.v1`
- Ledger payload class: `ContractClauseRetiredPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `reason` | string | yes | Why. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "reason": "Replaced by the amended contract"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/ContractClause.Retired/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.ContractClause.Retired.v1"
}
```

## Correspondence.ClearanceGranted

An account was named as able to read a privileged item (ADR-0016).

- CloudEvents type: `tl.core.Correspondence.ClearanceGranted.v1`
- Ledger payload class: `CorrespondenceClearanceGrantedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `account` | string | yes | The account name. |
| `granted_on` | string | yes | ISO date. |
| `reason` | string | yes | Why. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "account": "user:amy",
      "granted_on": "2026-10-17",
      "reason": "Counsel"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Correspondence.ClearanceGranted/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Correspondence.ClearanceGranted.v1"
}
```

## Correspondence.ClearanceWithdrawn

An account was removed from the readers of a privileged item.

- CloudEvents type: `tl.core.Correspondence.ClearanceWithdrawn.v1`
- Ledger payload class: `CorrespondenceClearanceWithdrawnPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `account` | string | yes | The account name. |
| `reason` | string | yes | Why. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "account": "user:amy",
      "reason": "Matter closed"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Correspondence.ClearanceWithdrawn/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Correspondence.ClearanceWithdrawn.v1"
}
```

## Correspondence.ConfidentialityChanged

The confidentiality class of an item changed (a controller's act, ADR-0016).

- CloudEvents type: `tl.core.Correspondence.ConfidentialityChanged.v1`
- Ledger payload class: `CorrespondenceConfidentialityChangedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `from_class` | string | yes | Class before. |
| `reason` | string | yes | Why. |
| `to_class` | string | yes | Class after. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "from_class": "internal",
      "reason": "Contains commercial terms",
      "to_class": "restricted"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Correspondence.ConfidentialityChanged/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Correspondence.ConfidentialityChanged.v1"
}
```

## Correspondence.Defined

A correspondence item was received, drafted or logged. The subject is the title of the `Record.Created` event that comes first.

- CloudEvents type: `tl.core.Correspondence.Defined.v1`
- Ledger payload class: `CorrespondenceDefinedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `body` | string or null | no | Plain text of the item or its summary. |
| `cc` | any | yes |  |
| `confidentiality` | string | yes | internal, restricted or privileged. |
| `direction` | string | yes | in, out or internal. |
| `domain` | string or null | no | Domain code when known at creation (an outgoing item). |
| `external_ref` | string or null | no | The sender's own reference. |
| `from_name` | string or null | no | Who sent it, as written. |
| `from_party_id` | string or null | no | Record id of the sending party, when known. |
| `in_reply_to` | string or null | no | Email In-Reply-To, normalised. |
| `medium` | string | yes | letter, email, portal, minutes or other. |
| `message_id` | string or null | no | Email Message-ID, normalised. |
| `number` | string | yes | The item number. |
| `received_on` | string or null | no | ISO date it arrived. |
| `received_via` | string | yes | upload, email or manual. |
| `responds_to_id` | string or null | no | Record id of the item this one answers, when stated. |
| `response_due` | string or null | no | ISO date an answer is due. |
| `response_required` | boolean or null | no | True when an answer is expected. |
| `sent_on` | string or null | no | ISO date the sender dated it. |
| `subtype` | string or null | no | Subtype when known at creation. |
| `to` | any | yes |  |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "body": "Please confirm the revised programme.",
      "cc": [],
      "confidentiality": "internal",
      "direction": "in",
      "external_ref": "MER/L/0042",
      "from_name": "Meridian Energy",
      "medium": "letter",
      "number": "P123-COR-0001",
      "received_on": "2026-10-17",
      "received_via": "upload",
      "response_required": true,
      "sent_on": "2026-10-16",
      "to": [
        {
          "email": null,
          "name": "Project manager",
          "party_id": null
        }
      ]
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Correspondence.Defined/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Correspondence.Defined.v1"
}
```

## Correspondence.Issued

An outgoing item was issued: its text was rendered to a PDF (stored in the slot `rendition`) and sent. Sending is a stub in Phase 1; nothing leaves the machine.

- CloudEvents type: `tl.core.Correspondence.Issued.v1`
- Ledger payload class: `CorrespondenceIssuedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `clock_ids` | any | yes |  |
| `date_reason` | string or null | no | Why the date is before the day it was recorded; null when it is that day. |
| `delivery` | string | yes | stub: no message was sent. |
| `feed_policy` | string or null | no | full, minimal or none: what the feed shows of the issue (the domain's policy, fixed when the event is written). Absent means the generic card. |
| `feed_text` | string or null | no | The line of the feed card when the policy is full or minimal. |
| `issued_on` | string | yes | ISO date of the issue. |
| `rendition_file_id` | string | yes | File id of the PDF rendition. |
| `rendition_sha256` | string | yes | Hex SHA-256 of the rendition. |
| `template` | string | yes | The letter template used. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "clock_ids": [],
      "date_reason": null,
      "delivery": "stub",
      "issued_on": "2026-10-17",
      "rendition_file_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "rendition_sha256": "0000000000000000000000000000000000000000000000000000000000000000",
      "template": "general-letter"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Correspondence.Issued/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Correspondence.Issued.v1"
}
```

## Correspondence.Reclassified

The domain or subtype of an item changed before it was issued. After issue a misfiled item gets a linked item in the right domain instead.

- CloudEvents type: `tl.core.Correspondence.Reclassified.v1`
- Ledger payload class: `CorrespondenceReclassifiedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `domain` | string | yes | Domain after. |
| `from_domain` | string or null | no | Domain before. |
| `from_subtype` | string or null | no | Subtype before. |
| `reason` | string | yes | Why. |
| `subtype` | string | yes | Subtype after. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "domain": "document_control",
      "from_domain": "general",
      "from_subtype": "letter",
      "reason": "It transmits drawings",
      "subtype": "submittal"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Correspondence.Reclassified/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Correspondence.Reclassified.v1"
}
```

## Correspondence.Responded

An answer to an item was issued or received.

- CloudEvents type: `tl.core.Correspondence.Responded.v1`
- Ledger payload class: `CorrespondenceRespondedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `responded_on` | string | yes | ISO date of the answer. |
| `response_id` | string or null | no | Record id of the answering item; null when the answer is not an item of the register (a Technical item answered in the form). |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "responded_on": "2026-10-17",
      "response_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P5"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Correspondence.Responded/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Correspondence.Responded.v1"
}
```

## Correspondence.Superseded

An item was replaced by another item; it stays in the ledger.

- CloudEvents type: `tl.core.Correspondence.Superseded.v1`
- Ledger payload class: `CorrespondenceSupersededPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `reason` | string | yes | Why. |
| `superseded_by_id` | string | yes | Record id of the replacing item. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "reason": "Corrected figures",
      "superseded_by_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P5"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Correspondence.Superseded/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Correspondence.Superseded.v1"
}
```

## Correspondence.ThreadAssigned

An item joined a thread, and optionally answers another item.

- CloudEvents type: `tl.core.Correspondence.ThreadAssigned.v1`
- Ledger payload class: `CorrespondenceThreadAssignedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `matched_by` | string | yes | header, reference_key, subject or manual. |
| `responds_to_id` | string or null | no | Record id of the item this one answers. |
| `thread_id` | string | yes | Record id of the thread. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "matched_by": "header",
      "responds_to_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "thread_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P6"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Correspondence.ThreadAssigned/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Correspondence.ThreadAssigned.v1"
}
```

## Correspondence.Triaged

A person confirmed the domain and subtype of a received item, with the records it refers to and the clocks that were started. A proposal by an agent is a proposal, not this event.

- CloudEvents type: `tl.core.Correspondence.Triaged.v1`
- Ledger payload class: `CorrespondenceTriagedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `clock_ids` | any | yes |  |
| `domain` | string | yes | Domain code. |
| `referenced_ids` | any | yes |  |
| `subtype` | string | yes | Subtype code. |
| `suggestion` | string or null | no | The domain the suggestion engine proposed, when it differs from the confirmed one; null otherwise. |
| `triaged_on` | string | yes | ISO date. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "clock_ids": [],
      "domain": "general",
      "referenced_ids": [],
      "subtype": "letter",
      "suggestion": null,
      "triaged_on": "2026-10-17"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Correspondence.Triaged/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Correspondence.Triaged.v1"
}
```

## Correspondence.Updated

The register fields of a draft or received item changed (the subject changes through the core `Record.Updated`).

- CloudEvents type: `tl.core.Correspondence.Updated.v1`
- Ledger payload class: `CorrespondenceUpdatedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `changes` | any | yes |  |
| `reason` | string or null | no | Why it changed. |

### Sample delivered event

```json
{
  "data": {
    "changes": {
      "body": [
        "Draft",
        "Final text"
      ]
    },
    "detail": {
      "changes": {
        "body": [
          "Draft",
          "Final text"
        ]
      },
      "reason": null
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Correspondence.Updated/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Correspondence.Updated.v1"
}
```

## CorrespondenceThread.Defined

A thread was opened by its first item.

- CloudEvents type: `tl.core.CorrespondenceThread.Defined.v1`
- Ledger payload class: `CorrespondenceThreadDefinedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `domain` | string or null | no | Domain code, when known. |
| `governing_item_id` | string | yes | Record id of the first item. |
| `item_on` | string or null | no | ISO date of the first item. |
| `number` | string | yes | The thread number. |
| `subject_key` | string | yes | The normalised subject. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "domain": null,
      "governing_item_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "item_on": "2026-10-17",
      "number": "P123-THR-0001",
      "subject_key": "revised programme"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/CorrespondenceThread.Defined/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.CorrespondenceThread.Defined.v1"
}
```

## CorrespondenceThread.ItemAdded

An item joined the thread.

- CloudEvents type: `tl.core.CorrespondenceThread.ItemAdded.v1`
- Ledger payload class: `CorrespondenceThreadItemAddedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `item_id` | string | yes | Record id of the item. |
| `item_on` | string or null | no | ISO date of the item. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "item_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "item_on": "2026-10-18"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/CorrespondenceThread.ItemAdded/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.CorrespondenceThread.ItemAdded.v1"
}
```

## CorrespondenceThread.StateChanged

A thread was closed or reopened.

- CloudEvents type: `tl.core.CorrespondenceThread.StateChanged.v1`
- Ledger payload class: `CorrespondenceThreadStateChangedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `reason` | string or null | no | Why. |
| `state` | string | yes | open or closed. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "reason": "Every question answered",
      "state": "closed"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/CorrespondenceThread.StateChanged/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.CorrespondenceThread.StateChanged.v1"
}
```

## CostCode.Defined

A cost code was registered (by the first snapshot that names it).

- CloudEvents type: `tl.core.CostCode.Defined.v1`
- Ledger payload class: `CostCodeDefinedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `code` | string | yes | The cost code. |
| `level` | integer | yes | Depth in the hierarchy. |
| `parent_code` | string or null | no | The parent code, or null. |
| `uom` | string or null | no | Unit of measure of the quantity figures. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "code": "4210-PIP-WLD",
      "level": 3,
      "parent_code": "4210-PIP",
      "uom": "in-dia"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/CostCode.Defined/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.CostCode.Defined.v1"
}
```

## CostCode.MeasuresRecorded

A snapshot stated the figures of a cost code.

- CloudEvents type: `tl.core.CostCode.MeasuresRecorded.v1`
- Ledger payload class: `CostCodeMeasuresRecordedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `as_of` | string | yes | YYYY-MM-DD. |
| `measures` | any | yes |  |
| `period` | string | yes | YYYY-MM. |
| `revision` | integer | yes | The snapshot's revision of the period. |
| `snapshot_id` | string | yes | The snapshot. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "as_of": "2026-09-30",
      "measures": {
        "amount_actual": 51240.0,
        "amount_budget": 96000.0,
        "amount_eac": 102440.0,
        "amount_earned": 48000.0,
        "amount_ftc": 51200.0,
        "hours_actual": 640.5,
        "hours_budget": 1200.0,
        "hours_eac": 1280.5,
        "hours_earned": 600.0,
        "hours_ftc": 640.0,
        "quantity_actual": 250.0,
        "quantity_budget": 480.0,
        "quantity_eac": 480.0,
        "quantity_earned": 250.0,
        "quantity_ftc": 230.0
      },
      "period": "2026-09",
      "revision": 1,
      "snapshot_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P6"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/CostCode.MeasuresRecorded/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.CostCode.MeasuresRecorded.v1"
}
```

## CostCode.Revised

A snapshot changed the description, parent or unit of measure of an existing cost code.

- CloudEvents type: `tl.core.CostCode.Revised.v1`
- Ledger payload class: `CostCodeRevisedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `changes` | any | yes |  |
| `snapshot_id` | string | yes | The snapshot that brought the change. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "changes": {
        "uom": [
          "ea",
          "in-dia"
        ]
      },
      "snapshot_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P6"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/CostCode.Revised/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.CostCode.Revised.v1"
}
```

## CostSnapshot.Defined

A period of figures was imported.

- CloudEvents type: `tl.core.CostSnapshot.Defined.v1`
- Ledger payload class: `CostSnapshotDefinedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `as_of` | string | yes | YYYY-MM-DD. |
| `currency` | string or null | no | ISO 4217 code, or null. |
| `new_code_count` | integer | yes | Codes created. |
| `period` | string | yes | YYYY-MM. |
| `revised_code_count` | integer | yes | Codes revised. |
| `revision` | integer | yes | 1 for the first import of the period. |
| `row_count` | integer | yes | Codes with figures. |
| `source_name` | string or null | no | Display name of the file. |
| `source_sha256` | string or null | no | SHA-256 of the file. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "as_of": "2026-09-30",
      "currency": "USD",
      "new_code_count": 3,
      "period": "2026-09",
      "revised_code_count": 0,
      "revision": 1,
      "row_count": 12,
      "source_name": "cost-2026-09.csv",
      "source_sha256": "0000000000000000000000000000000000000000000000000000000000000000"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/CostSnapshot.Defined/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.CostSnapshot.Defined.v1"
}
```

## Crew.Disbanded

The crew was disbanded. Stream type `assign.Crew`.

- CloudEvents type: `tl.core.Crew.Disbanded.v1`
- Ledger payload class: `CrewDisbandedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `feed_policy` | string | yes | Always `none`: a crew makes no feed card. |
| `record_id` | string | yes | The crew. |
| `to_day` | string | yes | The last day of every open span: the day of the act. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "feed_policy": "none",
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6C1",
      "to_day": "2026-12-09"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Crew.Disbanded/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Crew.Disbanded.v1"
}
```

## Crew.ForemanSet

A member became foreman. Stream type `assign.Crew`.

- CloudEvents type: `tl.core.Crew.ForemanSet.v1`
- Ledger payload class: `CrewForemanSetPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `account_id` | string | yes | Actor text of the foreman. |
| `feed_policy` | string | yes | Always `none`: a crew makes no feed card. |
| `from_day` | string | yes | First day as foreman. |
| `record_id` | string | yes | The crew. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "account_id": "user:ria",
      "feed_policy": "none",
      "from_day": "2026-12-02",
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6C1"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Crew.ForemanSet/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Crew.ForemanSet.v1"
}
```

## Crew.Formed

A crew was formed. Stream type `assign.Crew`.

- CloudEvents type: `tl.core.Crew.Formed.v1`
- Ledger payload class: `CrewFormedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `feed_policy` | string | yes | Always `none`: a crew makes no feed card. |
| `from_day` | string | yes | First day of its members and its foreman. |
| `name` | string | yes | The crew's name. |
| `record_id` | string | yes | The crew. |
| `trade` | string or null | no | The trade, or null. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "feed_policy": "none",
      "from_day": "2026-12-02",
      "name": "Concrete A",
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6C1",
      "trade": "concrete"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Crew.Formed/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Crew.Formed.v1"
}
```

## Crew.MemberAdded

A person joined the crew. Stream type `assign.Crew`.

- CloudEvents type: `tl.core.Crew.MemberAdded.v1`
- Ledger payload class: `CrewMemberAddedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `account_id` | string | yes | Actor text of the member. |
| `feed_policy` | string | yes | Always `none`: a crew makes no feed card. |
| `from_day` | string | yes | First day in the crew. |
| `record_id` | string | yes | The crew. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "account_id": "user:rob",
      "feed_policy": "none",
      "from_day": "2026-12-02",
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6C1"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Crew.MemberAdded/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Crew.MemberAdded.v1"
}
```

## Crew.MemberEnded

A person's time in the crew was ended. Stream type `assign.Crew`.

- CloudEvents type: `tl.core.Crew.MemberEnded.v1`
- Ledger payload class: `CrewMemberEndedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `account_id` | string | yes | Actor text of the member. |
| `feed_policy` | string | yes | Always `none`: a crew makes no feed card. |
| `record_id` | string | yes | The crew. |
| `to_day` | string | yes | Last day in the crew. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "account_id": "user:rob",
      "feed_policy": "none",
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6C1",
      "to_day": "2026-12-09"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Crew.MemberEnded/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Crew.MemberEnded.v1"
}
```

## Cwp.PartyAssigned

A construction work package was assigned to a party.

- CloudEvents type: `tl.core.Cwp.PartyAssigned.v1`
- Ledger payload class: `CwpPartyAssignedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `at` | string or null | no | UTC timestamp of the assignment. |
| `feed_policy` | string | yes | The feed policy the handler fixed when it wrote the event; always "none" (no feed card). |
| `party` | string or null | no | The party in words (at most 120 characters), or null to clear it. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "at": "2026-11-02T09:00:00Z",
      "feed_policy": "none",
      "party": "North Piping Ltd"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Cwp.PartyAssigned/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Cwp.PartyAssigned.v1"
}
```

## Cwp.SubcontractProgressRecorded

Progress of a subcontracted construction work package was recorded from a file.

- CloudEvents type: `tl.core.Cwp.SubcontractProgressRecorded.v1`
- Ledger payload class: `CwpSubcontractProgressRecordedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `at` | string or null | no | UTC timestamp the progress was reported as of. |
| `feed_policy` | string | yes | The feed policy the handler fixed when it wrote the event; always "none" (no feed card). |
| `rows` | any | yes |  |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "at": "2026-11-06T12:00:00Z",
      "feed_policy": "none",
      "rows": [
        {
          "commodity": "piping",
          "percent": "40.0"
        }
      ]
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Cwp.SubcontractProgressRecorded/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Cwp.SubcontractProgressRecorded.v1"
}
```

## DerivedDocument.ContentRecorded

One extractor pass over a source file finished: a new content revision of the derived document. The rows are in the result file; this event keeps the counts, the file's hash and the extractor's real metadata.

- CloudEvents type: `tl.core.DerivedDocument.ContentRecorded.v1`
- Ledger payload class: `DerivedDocumentContentRecordedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `column_count` | integer | yes | Columns read. |
| `content_rev` | integer | yes | Content revision, from 1. |
| `extraction_status` | string | yes | ok, metadata_only, unsupported or failed. |
| `extractor` | string | yes | Extractor name. |
| `extractor_notes` | any | no | The extractor's notes. |
| `extractor_version` | string | yes | Extractor version. |
| `file_metadata` | any | no | The real file metadata. |
| `job_id` | string or null | no | Record id of the processing job. |
| `method` | string | yes | manual, automated or hybrid, after this pass. |
| `problem_count` | integer | yes | Reading problems reported by the extractor. |
| `result_file_id` | string or null | no | The result file, when the pass produced rows. |
| `result_sha256` | string or null | no | Hex SHA-256 of the result file. |
| `row_count` | integer | yes | Rows read. |
| `source_file_id` | string | yes | The file the extractor read. |
| `source_kind` | string | yes | rendition or upload. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "column_count": 0,
      "content_rev": 1,
      "extraction_status": "metadata_only",
      "extractor": "pdf",
      "extractor_notes": [
        "content extraction stubbed (ADR-0008 decision 8)"
      ],
      "extractor_version": "1",
      "file_metadata": {
        "content_type": "application/pdf",
        "page_count": 2,
        "sha256": "0000000000000000000000000000000000000000000000000000000000000000",
        "size": 1024
      },
      "job_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P8",
      "method": "automated",
      "problem_count": 0,
      "result_file_id": null,
      "result_sha256": null,
      "row_count": 0,
      "source_file_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
      "source_kind": "rendition"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/DerivedDocument.ContentRecorded/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.DerivedDocument.ContentRecorded.v1"
}
```

## DerivedDocument.Defined

A derived document was opened for a source revision and a document schema.

- CloudEvents type: `tl.core.DerivedDocument.Defined.v1`
- Ledger payload class: `DerivedDocumentDefinedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `method` | string | yes | manual, automated or hybrid. |
| `previous_derived_id` | string or null | no | Record id of the derived document of the previous revision, when there is one. |
| `schema_code` | string | yes | The schema code. |
| `schema_id` | string | yes | Record id of the document schema version. |
| `schema_version` | string | yes | The schema version. |
| `source_document_id` | string | yes | Record id of the source document. |
| `source_document_number` | string | yes | The document number. |
| `source_ref` | string | yes | The provenance string src.doc.<number>@<revision>. |
| `source_revision_code` | string | yes | The revision code. |
| `source_revision_id` | string | yes | Record id of the source revision. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "method": "automated",
      "previous_derived_id": null,
      "schema_code": "instrument-index",
      "schema_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P7",
      "schema_version": "1.0.0",
      "source_document_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "source_document_number": "ISD-001",
      "source_ref": "src.doc.ISD-001@A",
      "source_revision_code": "A",
      "source_revision_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P6"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/DerivedDocument.Defined/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.DerivedDocument.Defined.v1"
}
```

## DerivedDocument.PublicationCompensated

The publication of a derived document was rolled back: reversing events for everything its import made were appended under a correlation id of their own. The original events stay in the ledger.

- CloudEvents type: `tl.core.DerivedDocument.PublicationCompensated.v1`
- Ledger payload class: `DerivedDocumentPublicationCompensatedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `compensation_correlation_id` | string | yes | The correlation id of the reversing events. |
| `content_rev` | integer | yes | The content revision whose publication was rolled back. |
| `import_correlation_id` | string | yes | The correlation id of the import that was rolled back. |
| `reason` | string | yes | Why. |
| `reversed_count` | integer | yes | Records reversed. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "compensation_correlation_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PC",
      "content_rev": 2,
      "import_correlation_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PB",
      "reason": "Loaded against the wrong revision",
      "reversed_count": 40
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/DerivedDocument.PublicationCompensated/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.DerivedDocument.PublicationCompensated.v1"
}
```

## DerivedDocument.Published

The rows of a valid content revision were published into target records as one correlated import. The payload names the records and links the import made, by id; the import's events also carry `import_correlation_id`, but that is a convenience for reading the ledger, not what compensation trusts.

- CloudEvents type: `tl.core.DerivedDocument.Published.v1`
- Ledger payload class: `DerivedDocumentPublishedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `content_rev` | integer | yes | The content revision published. |
| `created_count` | integer | yes | Records created. |
| `import_correlation_id` | string | yes | The correlation id of every event of the import. |
| `link_ids` | array | yes | The ids of the `derived_from` links the import created, exactly. |
| `mapping_hash` | string | yes | Hex SHA-256 of the mapping applied. |
| `record_ids` | array | yes | The ids of the records the import created, exactly. Compensation reverses these and nothing else; it never reads 'the events that carry this correlation id' (a client can set a correlation id). |
| `result_sha256` | string | yes | Hex SHA-256 of the rows published. |
| `target_kind` | string | yes | tags or documents. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "content_rev": 2,
      "created_count": 40,
      "import_correlation_id": "derive:01J9Z6Q4W3X2Y1V0T9S8R7Q6PB",
      "link_ids": [],
      "mapping_hash": "0000000000000000000000000000000000000000000000000000000000000000",
      "record_ids": [],
      "result_sha256": "0000000000000000000000000000000000000000000000000000000000000000",
      "target_kind": "tags"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/DerivedDocument.Published/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.DerivedDocument.Published.v1"
}
```

## DerivedDocument.Validated

A content revision was checked against a document schema version. The row and field problems are in the report file; this event keeps the verdict and the counts.

- CloudEvents type: `tl.core.DerivedDocument.Validated.v1`
- Ledger payload class: `DerivedDocumentValidatedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `content_rev` | integer | yes | The content revision checked. |
| `error_count` | integer | yes | Errors found. |
| `job_id` | string or null | no | Record id of the processing job, when one ran it. |
| `report_file_id` | string or null | no | The report file. |
| `report_sha256` | string or null | no | Hex SHA-256 of the report. |
| `schema_code` | string | yes | Schema code. |
| `schema_id` | string | yes | Record id of the schema version. |
| `schema_version` | string | yes | Schema version. |
| `validation_status` | string | yes | valid or invalid. |
| `warning_count` | integer | yes | Warnings found. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "content_rev": 1,
      "error_count": 1,
      "job_id": null,
      "report_file_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PA",
      "report_sha256": "0000000000000000000000000000000000000000000000000000000000000000",
      "schema_code": "instrument-index",
      "schema_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P7",
      "schema_version": "1.0.0",
      "validation_status": "invalid",
      "warning_count": 0
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/DerivedDocument.Validated/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.DerivedDocument.Validated.v1"
}
```

## Distribution.Issued

A form was distributed: who is asked for it, how often and until when. The audience is the controller's entries, never the people they resolve to. Stream type `forms.Distribution`.

- CloudEvents type: `tl.core.Distribution.Issued.v1`
- Ledger payload class: `DistributionIssuedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `active_from` | string | yes | First day, `YYYY-MM-DD`. |
| `active_until` | string or null | no | Last day, `YYYY-MM-DD`, or null. |
| `at` | string or null | no | When it happened in the field; absent means the recorded time. |
| `audience` | any | yes |  |
| `cadence` | string | yes | once, daily or each_shift. |
| `due_time` | string or null | no | `HH:MM` in the project zone, or null. |
| `feed_policy` | string | yes | Always `none`: no feed card. |
| `form_code` | string | yes | The form code of the lineage. |
| `heading` | string | yes | What the list shows, typed by the controller. |
| `record_id` | string | yes | The distribution. |
| `surfaces` | any | yes |  |
| `version_policy` | string | yes | `latest`, or the number of one Published version. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "active_from": "2026-12-21",
      "active_until": null,
      "audience": [
        "account:cbrooks"
      ],
      "cadence": "each_shift",
      "due_time": "06:30",
      "feed_policy": "none",
      "form_code": "daily-prestart",
      "heading": "Daily pre-start",
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2",
      "surfaces": [
        "web"
      ],
      "version_policy": "latest"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Distribution.Issued/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Distribution.Issued.v1"
}
```

## Distribution.Withdrawn

A distribution was withdrawn; the form is no longer due from anyone through it. Stream type `forms.Distribution`.

- CloudEvents type: `tl.core.Distribution.Withdrawn.v1`
- Ledger payload class: `DistributionWithdrawnPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `at` | string or null | no | When it happened in the field; absent means the recorded time. |
| `feed_policy` | string | yes | Always `none`: no feed card. |
| `record_id` | string | yes | The distribution. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "feed_policy": "none",
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Distribution.Withdrawn/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Distribution.Withdrawn.v1"
}
```

## Document.CurrentRevisionChanged

The revision in force for a document changed (an issue, a supersession or a void). Carries the new denormalised values; all null when no revision is current.

- CloudEvents type: `tl.core.Document.CurrentRevisionChanged.v1`
- Ledger payload class: `DocumentCurrentRevisionChangedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `current_revision_class` | string or null | no | Its status class. |
| `current_revision_code` | string or null | no | Its revision code. |
| `current_revision_id` | string or null | no | Record id of the new current revision; null when none. |
| `current_revision_issued_on` | string or null | no | ISO date it was issued. |
| `current_revision_status` | string or null | no | Its issue status. |
| `previous_revision_id` | string or null | no | Record id of the revision that was current before. |
| `reason` | string | yes | Why: issued, superseded, voided. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "current_revision_class": "construction",
      "current_revision_code": "B",
      "current_revision_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P6",
      "current_revision_issued_on": "2026-10-13",
      "current_revision_status": "IFC",
      "previous_revision_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "reason": "issued"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Document.CurrentRevisionChanged/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Document.CurrentRevisionChanged.v1"
}
```

## Document.Defined

A document was registered under its number.

- CloudEvents type: `tl.core.Document.Defined.v1`
- Ledger payload class: `DocumentDefinedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `confidentiality` | string or null | no | Confidentiality class label. |
| `discipline` | string or null | no | Discipline code. |
| `doc_type` | string or null | no | Document type code. |
| `number` | string | yes | The document number. |
| `originator` | string or null | no | Who produced the document. |
| `pattern_code` | string or null | no | Code of the numbering pattern the number was checked against. |
| `revision_scheme` | string | yes | Code of the revision scheme. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "confidentiality": "internal",
      "discipline": "PIP",
      "doc_type": "ISO",
      "number": "ISO-1234",
      "originator": "Acme Engineering",
      "pattern_code": "document",
      "revision_scheme": "alpha"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Document.Defined/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Document.Defined.v1"
}
```

## Document.Superseded

A document was replaced by another document; it stays in the ledger and its links go stale.

- CloudEvents type: `tl.core.Document.Superseded.v1`
- Ledger payload class: `DocumentSupersededPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `reason` | string | yes | Why. |
| `superseded_by` | string | yes | Record id of the document that replaces this one. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "reason": "Merged into the new isometric set",
      "superseded_by": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P6"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Document.Superseded/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Document.Superseded.v1"
}
```

## Document.Updated

The register fields of a document changed (the title changes through the core `Record.Updated`).

- CloudEvents type: `tl.core.Document.Updated.v1`
- Ledger payload class: `DocumentUpdatedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `changes` | any | yes |  |
| `reason` | string or null | no | Why it changed. |

### Sample delivered event

```json
{
  "data": {
    "changes": {
      "discipline": [
        "MEC",
        "PIP"
      ]
    },
    "detail": {
      "changes": {
        "discipline": [
          "MEC",
          "PIP"
        ]
      },
      "reason": "Moved to the piping group"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Document.Updated/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Document.Updated.v1"
}
```

## DocumentSchema.Defined

A version of a document schema was registered.

- CloudEvents type: `tl.core.DocumentSchema.Defined.v1`
- Ledger payload class: `DocumentSchemaDefinedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `code` | string | yes | The schema's name. |
| `content_hash` | string | yes | Hex SHA-256 of the canonical schema and mapping. |
| `doc_types` | any | no | Document type codes it applies to; empty means any. |
| `json_schema` | any | yes |  |
| `key_column` | string or null | no | The column that identifies a row. |
| `mapping` | any | no | The publish mapping, or null. |
| `mapping_notes` | string or null | no | Notes. |
| `ordinal` | integer | yes | Position among the versions of the code in the scope, from 1. |
| `sample` | any | no | Example rows. |
| `semver` | string | yes | Semantic version `major.minor.patch`. |
| `target_kind` | string or null | no | tags, documents or null. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "code": "instrument-index",
      "content_hash": "0000000000000000000000000000000000000000000000000000000000000000",
      "doc_types": [
        "IDX"
      ],
      "json_schema": {
        "properties": {
          "tag": {
            "type": "string"
          }
        },
        "required": [
          "tag"
        ],
        "type": "object"
      },
      "key_column": "tag",
      "mapping": null,
      "mapping_notes": null,
      "ordinal": 1,
      "sample": [
        {
          "tag": "47-FV-1001"
        }
      ],
      "semver": "1.0.0",
      "target_kind": "tags"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/DocumentSchema.Defined/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.DocumentSchema.Defined.v1"
}
```

## DocumentSchema.Retired

A version of a document schema was retired; documents that named it keep it.

- CloudEvents type: `tl.core.DocumentSchema.Retired.v1`
- Ledger payload class: `DocumentSchemaRetiredPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `reason` | string | yes | Why. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "reason": "Replaced by 1.1.0"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/DocumentSchema.Retired/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.DocumentSchema.Retired.v1"
}
```

## EWPRef.Defined

An engineering work package of the owner was recorded.

- CloudEvents type: `tl.core.EWPRef.Defined.v1`
- Ledger payload class: `EWPRefDefinedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `actual_date` | string or null | no | YYYY-MM-DD, or null. |
| `constraint_source` | boolean | yes | True when the package can hold back field work. |
| `forecast_date` | string or null | no | YYYY-MM-DD, or null. |
| `package_no` | string | yes | The package number as the owner writes it. |
| `source_system` | string or null | no | The owner's system, or null. |
| `status_text` | string or null | no | The status in the owner's words, or null. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "actual_date": null,
      "constraint_source": true,
      "forecast_date": "2026-11-20",
      "package_no": "EWP-0042",
      "source_system": "Owner portal",
      "status_text": "In review"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/EWPRef.Defined/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.EWPRef.Defined.v1"
}
```

## EWPRef.Updated

The status, dates or constraint flag of an engineering package changed.

- CloudEvents type: `tl.core.EWPRef.Updated.v1`
- Ledger payload class: `EWPRefUpdatedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `changes` | any | yes |  |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "changes": {
        "status_text": [
          "In review",
          "Approved"
        ]
      }
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/EWPRef.Updated/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.EWPRef.Updated.v1"
}
```

## Enricher.Disabled

An enricher was switched off.

- CloudEvents type: `tl.core.Enricher.Disabled.v1`
- Ledger payload class: `EnricherDisabledPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `enricher_id` | string | yes | Enricher id. |
| `reason` | string or null | no | Why. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "enricher_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P13",
      "reason": "wrong labels"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Enricher.Disabled/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Enricher.Disabled.v1"
}
```

## Enricher.Enabled

An enricher was switched on.

- CloudEvents type: `tl.core.Enricher.Enabled.v1`
- Ledger payload class: `EnricherEnabledPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `enricher_id` | string | yes | Enricher id. |
| `reason` | string or null | no | Why. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "enricher_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P13",
      "reason": "after evaluation"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Enricher.Enabled/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Enricher.Enabled.v1"
}
```

## Enricher.Registered

An enricher was registered. It starts disabled.

- CloudEvents type: `tl.core.Enricher.Registered.v1`
- Ledger payload class: `EnricherRegisteredPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `access` | string | yes | user or controller. |
| `code_version` | string | yes | The plugin's own version. |
| `enabled` | boolean or null | no | Whether it runs. |
| `enricher_id` | string | yes | Enricher id. |
| `integration_app` | string or null | no | Integration app name. |
| `model_ref` | string or null | no | Null for a deterministic enricher. |
| `name` | string | yes | Enricher name; one path segment of the enrich. layer. |
| `owner` | string | yes | Owner actor. |
| `properties` | any | yes |  |
| `service_actor` | string | yes | svc:enricher-<slug>. |
| `version` | integer | yes | Registration version. |
| `when` | any | yes |  |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "access": "user",
      "code_version": "1.0.0",
      "enabled": false,
      "enricher_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P13",
      "integration_app": null,
      "model_ref": null,
      "name": "doc_classifier",
      "owner": "user:jsmith",
      "properties": [
        {
          "kind": "string",
          "name": "doc_type",
          "policy": "propose",
          "threshold": 0.9
        }
      ],
      "service_actor": "svc:enricher-doc-classifier",
      "version": 1,
      "when": {
        "event_types": [
          "File.Processed"
        ]
      }
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Enricher.Registered/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Enricher.Registered.v1"
}
```

## Enricher.Revised

An enricher's registration changed; the event carries the whole new registration.

- CloudEvents type: `tl.core.Enricher.Revised.v1`
- Ledger payload class: `EnricherRevisedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `enricher` | any | yes |  |
| `enricher_id` | string | yes | Enricher id. |
| `reason` | string | yes | Why. |
| `version` | integer | yes | The new registration version. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "enricher": {
        "name": "doc_classifier",
        "version": 2
      },
      "enricher_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P13",
      "reason": "auto-accept above 0.95",
      "version": 2
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Enricher.Revised/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Enricher.Revised.v1"
}
```

## Enrichment.Accepted

A person (or the enricher's own auto policy) accepted a value: it is now written to the enricher's layer of the record.

- CloudEvents type: `tl.core.Enrichment.Accepted.v1`
- Ledger payload class: `EnrichmentAcceptedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `automatic` | boolean | yes | True for the auto policy. |
| `by` | string | yes | The accepting person, or the enricher's service actor. |
| `value_id` | string | yes | Value id. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "automatic": false,
      "by": "user:mlee",
      "value_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P14"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Enrichment.Accepted/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Enrichment.Accepted.v1"
}
```

## Enrichment.Proposed

An enricher proposed a value for a property of its own layer of a record. A shadow value is for evaluation and admins only.

- CloudEvents type: `tl.core.Enrichment.Proposed.v1`
- Ledger payload class: `EnrichmentProposedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `acceptance_state` | string | yes | shadow or proposed. |
| `confidence` | number | yes | 0 to 1. |
| `enricher` | string | yes | Enricher name. |
| `enricher_version` | string | yes | The plugin's version. |
| `inputs` | any | yes |  |
| `model_ref` | string or null | no | Null for a deterministic enricher. |
| `produced_at` | string | yes | ISO-8601 time. |
| `property_path` | string | yes | enrich.<enricher>.<property>. |
| `target` | any | yes |  |
| `value` | any | no | A scalar or a list of scalars. |
| `value_id` | string | yes | Value id. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "acceptance_state": "proposed",
      "confidence": 0.9,
      "enricher": "doc_classifier",
      "enricher_version": "1.0.0",
      "inputs": [
        {
          "file_sha256": "2222222222222222222222222222222222222222222222222222222222222222",
          "record": {
            "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P6",
            "key": "ISD-001",
            "record_type": "documents.Document",
            "version": 4
          }
        }
      ],
      "model_ref": null,
      "produced_at": "2026-10-17T03:14:07.000000Z",
      "property_path": "enrich.doc_classifier.doc_type",
      "target": {
        "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P6",
        "key": "ISD-001",
        "record_type": "documents.Document",
        "version": 4
      },
      "value": "ISO",
      "value_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P14"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Enrichment.Proposed/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Enrichment.Proposed.v1"
}
```

## Enrichment.Rejected

A value was rejected by a person, or replaced by a newer proposal.

- CloudEvents type: `tl.core.Enrichment.Rejected.v1`
- Ledger payload class: `EnrichmentRejectedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `by` | string | yes | The person, or the enricher's service actor for a replacement. |
| `reason` | string | yes | Why. |
| `value_id` | string | yes | Value id. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "by": "user:mlee",
      "reason": "wrong type",
      "value_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P14"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Enrichment.Rejected/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Enrichment.Rejected.v1"
}
```

## Feed.Edited

A post was edited. The payload is a full replacement of the body and its tags; the earlier text stays in the ledger, so edits are visible history (brief 21.1).

- CloudEvents type: `tl.core.Feed.Edited.v1`
- Ledger payload class: `FeedEditedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `body` | string | yes |  |
| `post_id` | string | yes |  |
| `record_ids` | array or null | no |  |
| `tags` | array or null | no |  |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "body": "Spool arrived, bevels damaged",
      "post_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "record_ids": [],
      "tags": []
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Feed.Edited/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Feed.Edited.v1"
}
```

## Feed.Posted

A post was made in a project feed. It is the first event of the post stream. The projection derives the effective importance from `importance` and the tags.

- CloudEvents type: `tl.core.Feed.Posted.v1`
- Ledger payload class: `FeedPostedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `author` | string | yes | Actor that posted. |
| `body` | string | yes | Text of the post. |
| `importance` | string | yes | Importance the author gave. The projection derives the effective level from it and the tags. |
| `post_id` | string | yes |  |
| `record_ids` | array or null | no | Records the post references, without repeats. |
| `tags` | array or null | no | Tags found in the body, after resolution. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "author": "user:mlee",
      "body": "Spool arrived #P123-REC-0003 #hold",
      "importance": "normal",
      "post_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "record_ids": [
        "01J9Z6Q4W3X2Y1V0T9S8R7Q6P6"
      ],
      "tags": [
        {
          "end": 28,
          "kind": "record",
          "namespace": null,
          "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P6",
          "start": 14,
          "text": "P123-REC-0003"
        },
        {
          "end": 34,
          "kind": "signal",
          "namespace": null,
          "record_id": null,
          "start": 29,
          "text": "hold"
        }
      ]
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Feed.Posted/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Feed.Posted.v1"
}
```

## Feed.Reacted

A reaction was set or cleared on a post. The actor of the event sets (`on` true) or clears (`on` false) one acknowledgement. Reactions are limited to `ack`, `+1` and `resolved` (brief 21.1).

- CloudEvents type: `tl.core.Feed.Reacted.v1`
- Ledger payload class: `FeedReactedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `on` | boolean | yes | True to set the reaction, false to clear it. |
| `post_id` | string | yes |  |
| `reaction` | string | yes | One of `ack`, `+1`, `resolved`. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "on": true,
      "post_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "reaction": "ack"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Feed.Reacted/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Feed.Reacted.v1"
}
```

## Feed.Retracted

A post was retracted. The projection keeps a tombstone row and drops the body.

- CloudEvents type: `tl.core.Feed.Retracted.v1`
- Ledger payload class: `FeedRetractedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `post_id` | string | yes |  |
| `reason` | string | yes | Why the post was retracted. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "post_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "reason": "Wrong project"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Feed.Retracted/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Feed.Retracted.v1"
}
```

## File.Processed

A file passed its scan and is available.

- CloudEvents type: `tl.core.File.Processed.v1`
- Ledger payload class: `FileProcessedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `file_id` | string | yes | File id. |
| `report` | any | no | Scan report. |
| `status` | string or null | no | available. |
| `supersedes` | any | no | Ids of the files this one replaced in a single-file slot. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "file_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P8",
      "report": {
        "scanner": "stub"
      },
      "status": "available",
      "supersedes": []
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/File.Processed/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.File.Processed.v1"
}
```

## File.Rejected

A file failed its scan and was rejected.

- CloudEvents type: `tl.core.File.Rejected.v1`
- Ledger payload class: `FileRejectedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `file_id` | string | yes | File id. |
| `reason` | string | yes | Why it was rejected. |
| `report` | any | no | Scan report. |
| `status` | string or null | no | rejected. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "file_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P8",
      "reason": "malware signature",
      "report": {
        "scanner": "stub"
      },
      "status": "rejected"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/File.Rejected/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.File.Rejected.v1"
}
```

## File.Uploaded

A file was uploaded and attached to a record; it is quarantined until its scan finishes.

- CloudEvents type: `tl.core.File.Uploaded.v1`
- Ledger payload class: `FileUploadedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `content_type` | string | yes | Media type. |
| `deduplicated` | boolean or null | no | True when the bytes already existed. |
| `file_id` | string | yes | File id. |
| `filename` | string | yes | Original file name. |
| `record_id` | string | yes | The record the file is attached to. |
| `revision` | integer or null | no | Position in the slot. |
| `sha256` | string | yes | SHA-256 of the bytes. |
| `size` | integer | yes | Size in bytes. |
| `slot` | string or null | no | File slot; null for a generic attachment. |
| `status` | string or null | no | quarantined. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "content_type": "application/pdf",
      "deduplicated": false,
      "file_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P8",
      "filename": "mtr.pdf",
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "revision": 1,
      "sha256": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
      "size": 1024,
      "slot": "mtr",
      "status": "quarantined"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/File.Uploaded/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.File.Uploaded.v1"
}
```

## GasTest.Recorded

A gas test was recorded. Stream type `permits.GasTest`.

- CloudEvents type: `tl.core.GasTest.Recorded.v1`
- Ledger payload class: `GasTestRecordedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `co_ppm` | string or null | no | CO ppm (decimal text), or null. |
| `feed_policy` | string | yes | Always `none`: permits make no feed card here. |
| `h2s_ppm` | string or null | no | H2S ppm (decimal text), or null. |
| `instrument_text` | string or null | no | The instrument, or null. |
| `lel_pct` | string or null | no | LEL percent (decimal text), or null. |
| `note` | string or null | no | A note, or null. |
| `o2_pct` | string or null | no | Oxygen percent (decimal text), or null. |
| `permit_id` | string | yes | The permit the test is for. |
| `record_id` | string | yes | The gastest. |
| `result` | string | yes | `pass` or `fail` (`GasResult`). |
| `taken_at` | string | yes | When the reading was taken. |
| `tester` | string | yes | Who took it. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "co_ppm": "2",
      "feed_policy": "none",
      "h2s_ppm": "0",
      "instrument_text": "MX6",
      "lel_pct": "0",
      "note": null,
      "o2_pct": "20.9",
      "permit_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2",
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2",
      "result": "pass",
      "taken_at": "2026-12-01T06:10:00Z",
      "tester": "Gus"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/GasTest.Recorded/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.GasTest.Recorded.v1"
}
```

## IWP.Created

An interim work package was created.

- CloudEvents type: `tl.core.IWP.Created.v1`
- Ledger payload class: `IWPCreatedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `crew_text` | string or null | no | The crew in words, or null. |
| `cwp_id` | string or null | no | The CWP, or null. |
| `discipline` | string | yes | Code of the code list `Discipline`. |
| `estimated_hours` | string or null | no | Decimal text with one decimal, or null. |
| `foreman` | string or null | no | Actor text `user:<name>`, or null. |
| `planned_finish` | string or null | no | YYYY-MM-DD, or null. |
| `planned_start` | string or null | no | YYYY-MM-DD, or null. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "crew_text": "Crew of six",
      "cwp_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P1",
      "discipline": "PIP",
      "estimated_hours": "120.0",
      "foreman": "user:ana",
      "planned_finish": "2026-11-13",
      "planned_start": "2026-11-02"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/IWP.Created/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.IWP.Created.v1"
}
```

## IWP.DocumentPinned

A document revision was pinned to an interim work package.

- CloudEvents type: `tl.core.IWP.DocumentPinned.v1`
- Ledger payload class: `IWPDocumentPinnedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `document_id` | string | yes | The document. |
| `revision_id` | string | yes | The revision pinned. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "document_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P1",
      "revision_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/IWP.DocumentPinned/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.IWP.DocumentPinned.v1"
}
```

## IWP.FieldCompleted

Field work on an interim work package was completed.

- CloudEvents type: `tl.core.IWP.FieldCompleted.v1`
- Ledger payload class: `IWPFieldCompletedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `at` | string | yes | UTC timestamp field work was completed. |
| `feed_policy` | string | yes | The feed policy the handler fixed when it wrote the event; always "none" (no feed card). |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "at": "2026-11-06T15:00:00Z",
      "feed_policy": "none"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/IWP.FieldCompleted/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.IWP.FieldCompleted.v1"
}
```

## IWP.Held

An interim work package was put on hold.

- CloudEvents type: `tl.core.IWP.Held.v1`
- Ledger payload class: `IWPHeldPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `by` | string | yes | The actor that held it. |
| `reason` | string | yes | Why it was held. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "by": "user:01J9Z6Q4W3X2Y1V0T9S8R7Q6P1",
      "reason": "Waiting for permit"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/IWP.Held/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.IWP.Held.v1"
}
```

## IWP.HoldReleased

The hold on an interim work package was lifted into a re-check.

- CloudEvents type: `tl.core.IWP.HoldReleased.v1`
- Ledger payload class: `IWPHoldReleasedPayload`
- Version: 1

### Payload fields

No fields.

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {},
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/IWP.HoldReleased/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.IWP.HoldReleased.v1"
}
```

## IWP.Issued

An interim work package was issued to its foreman.

- CloudEvents type: `tl.core.IWP.Issued.v1`
- Ledger payload class: `IWPIssuedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `by` | string | yes | The actor that issued it. |
| `foreman` | string | yes | The foreman (`user:<name>`). |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "by": "user:01J9Z6Q4W3X2Y1V0T9S8R7Q6P1",
      "foreman": "user:ana"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/IWP.Issued/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.IWP.Issued.v1"
}
```

## IWP.ProgressRecorded

The earned progress of an interim work package was recorded.

- CloudEvents type: `tl.core.IWP.ProgressRecorded.v1`
- Ledger payload class: `IWPProgressRecordedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `at` | string | yes | UTC timestamp the progress was earned as of. |
| `earned_pct` | string | yes | Earned percent, decimal text with one decimal. |
| `edition` | string | yes | The `package@version` of the rules of credit used. |
| `feed_policy` | string | yes | The feed policy the handler fixed when it wrote the event; always "none" (no feed card). |
| `iwp_id` | string | yes | The IWP. |
| `manual` | any | no | The whole list of manual credit in force, at most 500 entries of `scope_item_id` and `step` (a step marked done by hand). Absent or null means none. Replaces the list of the previous figure. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "at": "2026-11-05T16:00:00Z",
      "earned_pct": "42.5",
      "edition": "co.acme.awp@1.1.0",
      "feed_policy": "none",
      "iwp_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P1"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/IWP.ProgressRecorded/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.IWP.ProgressRecorded.v1"
}
```

## IWP.ReadinessEvaluated

The readiness of an interim work package was evaluated (low importance).

- CloudEvents type: `tl.core.IWP.ReadinessEvaluated.v1`
- Ledger payload class: `IWPReadinessEvaluatedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `checks` | any | yes |  |
| `evaluated_at` | string | yes | UTC timestamp text. |
| `facts_hash` | string | yes | SHA-256 hex of the canonical facts. |
| `feed_policy` | string | yes | The feed policy the handler fixed when it wrote the event; always "none" (no feed card). |
| `iwp_id` | string | yes | The IWP. |
| `ready` | boolean | yes | True when no check blocks. |
| `today` | string | yes | YYYY-MM-DD the evaluation was made for. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "checks": [
        {
          "count_ok": 3,
          "count_total": 3,
          "detail": "All current",
          "name": "documents_current",
          "resolve_via": [],
          "state": "ok",
          "version": "1"
        }
      ],
      "evaluated_at": "2026-11-02T08:00:00Z",
      "facts_hash": "0000000000000000000000000000000000000000000000000000000000000000",
      "feed_policy": "none",
      "iwp_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P1",
      "ready": true,
      "today": "2026-11-02"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/IWP.ReadinessEvaluated/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.IWP.ReadinessEvaluated.v1"
}
```

## IWP.Ready

An interim work package turned ready.

- CloudEvents type: `tl.core.IWP.Ready.v1`
- Ledger payload class: `IWPReadyPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `evaluated_at` | string | yes | UTC timestamp text of the evaluation. |
| `iwp_id` | string | yes | The IWP. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "evaluated_at": "2026-11-02T08:00:00Z",
      "iwp_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P1"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/IWP.Ready/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.IWP.Ready.v1"
}
```

## IWP.Revised

Fields of an interim work package changed.

- CloudEvents type: `tl.core.IWP.Revised.v1`
- Ledger payload class: `IWPRevisedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `changes` | any | yes |  |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "changes": {
        "foreman": [
          null,
          "user:ana"
        ]
      }
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/IWP.Revised/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.IWP.Revised.v1"
}
```

## IWP.ScopeAdded

A record was added to the scope of an interim work package.

- CloudEvents type: `tl.core.IWP.ScopeAdded.v1`
- Ledger payload class: `IWPScopeAddedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `feed_policy` | string | yes | The feed policy the handler fixed when it wrote the event; always "none" (no feed card). |
| `record_id` | string | yes | The scope item or tag added. |
| `record_type` | string | yes | Its record type. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "feed_policy": "none",
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2",
      "record_type": "awp.ScopeItem"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/IWP.ScopeAdded/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.IWP.ScopeAdded.v1"
}
```

## IWP.ScopeRemoved

A record was removed from the scope of an interim work package.

- CloudEvents type: `tl.core.IWP.ScopeRemoved.v1`
- Ledger payload class: `IWPScopeRemovedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `feed_policy` | string | yes | The feed policy the handler fixed when it wrote the event; always "none" (no feed card). |
| `record_id` | string | yes | The scope item or tag removed. |
| `record_type` | string | yes | Its record type. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "feed_policy": "none",
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2",
      "record_type": "awp.ScopeItem"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/IWP.ScopeRemoved/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.IWP.ScopeRemoved.v1"
}
```

## IWP.SignedOff

A role signed off an interim work package.

- CloudEvents type: `tl.core.IWP.SignedOff.v1`
- Ledger payload class: `IWPSignedOffPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `by` | string | yes | The actor that signed (`user:<id>`). |
| `record_hash` | string | yes | SHA-256 of the package as signed, hex. |
| `role` | string | yes | The role signed for. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "by": "user:01J9Z6Q4W3X2Y1V0T9S8R7Q6P1",
      "record_hash": "0000000000000000000000000000000000000000000000000000000000000000",
      "role": "foreman"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/IWP.SignedOff/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.IWP.SignedOff.v1"
}
```

## IWP.Split

An interim work package was split into new ones.

- CloudEvents type: `tl.core.IWP.Split.v1`
- Ledger payload class: `IWPSplitPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `new_ids` | any | yes |  |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "new_ids": [
        "01J9Z6Q4W3X2Y1V0T9S8R7Q6P1",
        "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2"
      ]
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/IWP.Split/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.IWP.Split.v1"
}
```

## IWP.Started

Field work on an interim work package started.

- CloudEvents type: `tl.core.IWP.Started.v1`
- Ledger payload class: `IWPStartedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `at` | string | yes | UTC timestamp field work started. |
| `feed_policy` | string | yes | The feed policy the handler fixed when it wrote the event; always "none" (no feed card). |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "at": "2026-11-03T07:00:00Z",
      "feed_policy": "none"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/IWP.Started/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.IWP.Started.v1"
}
```

## IWPCloseout.Recorded

The closeout of an interim work package was recorded.

- CloudEvents type: `tl.core.IWPCloseout.Recorded.v1`
- Ledger payload class: `IWPCloseoutRecordedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `actual_hours` | string or null | no | Actual hours, decimal text with one decimal, or null. |
| `actuals_file_id` | string or null | no | The file that holds the actuals, or null. |
| `at` | string or null | no | UTC timestamp the closeout was recorded. |
| `feedback` | string or null | no | Lessons and feedback in words (at most 1000 characters), or null. |
| `redlines_file_id` | string or null | no | The file that holds the redlines, or null. |
| `remaining_punch` | integer or null | no | Punch items still open at closeout, or null. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "actual_hours": "118.5",
      "actuals_file_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2",
      "at": "2026-11-09T10:00:00Z",
      "redlines_file_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P3",
      "remaining_punch": 2
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/IWPCloseout.Recorded/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.IWPCloseout.Recorded.v1"
}
```

## Inbound.Applied

A delivery was mapped and its commands ran (or, for a dry-run endpoint, were planned).

- CloudEvents type: `tl.core.Inbound.Applied.v1`
- Ledger payload class: `InboundAppliedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `command_count` | integer | yes | Commands run or planned. |
| `delivery_id` | string | yes | Delivery id. |
| `dry_run` | boolean | yes | True when nothing ran. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "command_count": 2,
      "delivery_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P12",
      "dry_run": false
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Inbound.Applied/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Inbound.Applied.v1"
}
```

## Inbound.Failed

A delivery could not be applied; it is in the error queue until an admin retries it.

- CloudEvents type: `tl.core.Inbound.Failed.v1`
- Ledger payload class: `InboundFailedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `code` | string | yes | A fixed code. |
| `delivery_id` | string | yes | Delivery id. |
| `message` | string | yes | A bounded message; never a payload excerpt. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "code": "key_not_found",
      "delivery_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P12",
      "message": "No record has the key 47-1234-W099."
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Inbound.Failed/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Inbound.Failed.v1"
}
```

## Inbound.Received

A signed POST was accepted and queued for mapping. The payload and the headers are not in the event.

- CloudEvents type: `tl.core.Inbound.Received.v1`
- Ledger payload class: `InboundReceivedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `delivery_id` | string | yes | Delivery id. |
| `endpoint_id` | string | yes | Endpoint id. |
| `endpoint_version` | integer | yes | The endpoint version it will be mapped by. |
| `payload_sha256` | string | yes | SHA-256 of the raw body. |
| `payload_size` | integer | yes | Body size in bytes. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "delivery_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P12",
      "endpoint_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
      "endpoint_version": 2,
      "payload_sha256": "0000000000000000000000000000000000000000000000000000000000000000",
      "payload_size": 412
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Inbound.Received/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Inbound.Received.v1"
}
```

## Inbound.Retried

An admin re-ran a failed delivery, optionally with a corrected payload.

- CloudEvents type: `tl.core.Inbound.Retried.v1`
- Ledger payload class: `InboundRetriedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `by` | string | yes | The admin. |
| `corrected_sha256` | string or null | no | SHA-256 of the corrected body, when one was supplied. |
| `delivery_id` | string | yes | Delivery id. |
| `original_sha256` | string | yes | SHA-256 of the received body. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "by": "user:jsmith",
      "corrected_sha256": "1111111111111111111111111111111111111111111111111111111111111111",
      "delivery_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P12",
      "original_sha256": "0000000000000000000000000000000000000000000000000000000000000000"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Inbound.Retried/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Inbound.Retried.v1"
}
```

## InboundEndpoint.Created

An inbound endpoint was created. It starts disabled and in dry-run mode. Its secret is held outside the ledger.

- CloudEvents type: `tl.core.InboundEndpoint.Created.v1`
- Ledger payload class: `InboundEndpointCreatedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `access` | string | yes | user or controller. |
| `allowed_commands` | any | yes |  |
| `app` | string | yes | Integration app name. |
| `auth` | string | yes | hmac_sha256 or jwt_hs256. |
| `dry_run` | boolean or null | no | Verify, map and plan only. |
| `enabled` | boolean or null | no | Whether it accepts deliveries. |
| `endpoint_id` | string | yes | Endpoint id. |
| `external_schema` | string or null | no | Which external schema the mapping reads. |
| `mapping` | string | yes | Restricted JSONata expression. |
| `mapping_language` | string | yes | jsonata-restricted@1. |
| `max_body_bytes` | integer | yes | Body cap. |
| `name` | string | yes | Endpoint name (slug). |
| `owner` | string | yes | Owner actor. |
| `rate_per_minute` | integer | yes | Rate bound. |
| `secret_id` | string | yes | Id of the first secret (not the secret). |
| `service_actor` | string | yes | svc:inbound-<app>.<endpoint>. |
| `version` | integer | yes | Endpoint version. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "access": "user",
      "allowed_commands": [
        "SetPsetValues"
      ],
      "app": "acme-nde",
      "auth": "hmac_sha256",
      "dry_run": true,
      "enabled": false,
      "endpoint_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
      "external_schema": null,
      "mapping": "results.{\"command\": \"SetPsetValues\", \"args\": {\"stream_id\": {\"$key\": weld}, \"pset\": \"nde\", \"values\": {\"result\": result}}}",
      "mapping_language": "jsonata-restricted@1",
      "max_body_bytes": 262144,
      "name": "results",
      "owner": "user:jsmith",
      "rate_per_minute": 60,
      "secret_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P10",
      "service_actor": "svc:inbound-acme-nde.results",
      "version": 1
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/InboundEndpoint.Created/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.InboundEndpoint.Created.v1"
}
```

## InboundEndpoint.Disabled

An endpoint stopped accepting deliveries; it answers 404.

- CloudEvents type: `tl.core.InboundEndpoint.Disabled.v1`
- Ledger payload class: `InboundEndpointDisabledPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `endpoint_id` | string | yes | Endpoint id. |
| `reason` | string or null | no | Why. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "endpoint_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
      "reason": "key leaked"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/InboundEndpoint.Disabled/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.InboundEndpoint.Disabled.v1"
}
```

## InboundEndpoint.Enabled

An endpoint started accepting deliveries.

- CloudEvents type: `tl.core.InboundEndpoint.Enabled.v1`
- Ledger payload class: `InboundEndpointEnabledPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `endpoint_id` | string | yes | Endpoint id. |
| `reason` | string or null | no | Why. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "endpoint_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
      "reason": "go live"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/InboundEndpoint.Enabled/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.InboundEndpoint.Enabled.v1"
}
```

## InboundEndpoint.Revised

An endpoint was revised; the event carries the whole new definition (no secret).

- CloudEvents type: `tl.core.InboundEndpoint.Revised.v1`
- Ledger payload class: `InboundEndpointRevisedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `endpoint` | any | yes |  |
| `endpoint_id` | string | yes | Endpoint id. |
| `reason` | string | yes | Why. |
| `version` | integer | yes | The new endpoint version. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "endpoint": {
        "dry_run": false,
        "name": "results",
        "version": 2
      },
      "endpoint_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
      "reason": "go live",
      "version": 2
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/InboundEndpoint.Revised/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.InboundEndpoint.Revised.v1"
}
```

## InboundEndpoint.SecretRotated

A new secret was issued; the previous one keeps verifying until the overlap ends (at most 24 hours).

- CloudEvents type: `tl.core.InboundEndpoint.SecretRotated.v1`
- Ledger payload class: `InboundEndpointSecretRotatedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `endpoint_id` | string | yes | Endpoint id. |
| `previous_expires_at` | string or null | no | ISO-8601 time when the previous secret stops. |
| `previous_secret_id` | string or null | no | Id of the secret being replaced. |
| `secret_id` | string | yes | Id of the new secret (not the secret). |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "endpoint_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
      "previous_expires_at": "2026-10-18T03:14:07.000000Z",
      "previous_secret_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P10",
      "secret_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P11"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/InboundEndpoint.SecretRotated/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.InboundEndpoint.SecretRotated.v1"
}
```

## Inspection.Cancelled

An inspection was cancelled. Stream type `quality.Inspection`.

- CloudEvents type: `tl.core.Inspection.Cancelled.v1`
- Ledger payload class: `InspectionCancelledPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `at` | string or null | no | When it happened in the field; absent means the recorded time (D19). |
| `feed_policy` | string | yes | Always `none`: no feed card. |
| `reason` | string or null | no | Why it was cancelled. |
| `record_id` | string | yes | The record. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "feed_policy": "none",
      "reason": "Work moved",
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Inspection.Cancelled/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Inspection.Cancelled.v1"
}
```

## Inspection.Planned

An inspection was planned. Stream type `quality.Inspection`.

- CloudEvents type: `tl.core.Inspection.Planned.v1`
- Ledger payload class: `InspectionPlannedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `area` | string or null | no | Area, or null. |
| `at` | string or null | no | When it happened in the field; absent means the recorded time (D19). |
| `feed_policy` | string | yes | Always `none`: no feed card. |
| `for_iwp_id` | string or null | no | The IWP it is for, or null. |
| `planned_on` | string or null | no | YYYY-MM-DD, or null. |
| `point` | string or null | no | hold, witness, review or surveillance. |
| `record_id` | string | yes | The record. |
| `reinspection_of_id` | string or null | no | The inspection it repeats, or null. |
| `subject_id` | string or null | no | The record inspected, or null. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "area": "A1",
      "feed_policy": "none",
      "for_iwp_id": null,
      "planned_on": "2026-12-05",
      "point": "hold",
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2",
      "reinspection_of_id": null,
      "subject_id": null
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Inspection.Planned/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Inspection.Planned.v1"
}
```

## Inspection.ResultRecorded

The result of an inspection was recorded. Stream type `quality.Inspection`.

- CloudEvents type: `tl.core.Inspection.ResultRecorded.v1`
- Ledger payload class: `InspectionResultRecordedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `answers` | any | no | List of answers. |
| `done_at` | string | yes | When it was done. |
| `feed_policy` | string | yes | Always `none`: no feed card. |
| `instrument_ids` | any | no | Ids of the instruments the readings were taken with. |
| `instrument_warnings` | any | no | List of `{id, why}`: instruments that could not be used on that day. |
| `note` | string or null | no | Note, or null. |
| `punch_item_ids` | any | no | Ids of the punch items raised. |
| `reading_on` | string or null | no | The site day of the reading, YYYY-MM-DD; with instrument_ids. |
| `record_id` | string | yes | The record. |
| `result` | string or null | no | accept, reject or conditional. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "answers": [
        {
          "note": null,
          "q": "q1",
          "value": true
        }
      ],
      "done_at": "2026-12-06T10:00:00Z",
      "feed_policy": "none",
      "note": null,
      "punch_item_ids": [],
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2",
      "result": "accept"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Inspection.ResultRecorded/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Inspection.ResultRecorded.v1"
}
```

## Inspection.Scheduled

An inspection was scheduled or rescheduled. Stream type `quality.Inspection`.

- CloudEvents type: `tl.core.Inspection.Scheduled.v1`
- Ledger payload class: `InspectionScheduledPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `at` | string or null | no | When it happened in the field; absent means the recorded time (D19). |
| `checklist_id` | string or null | no | The checklist. |
| `checklist_version` | integer or null | no | Version of the checklist. |
| `feed_policy` | string | yes | Always `none`: no feed card. |
| `inspector` | string or null | no | Who inspects. |
| `record_id` | string | yes | The record. |
| `scheduled_for` | string or null | no | YYYY-MM-DD. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "checklist_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P3",
      "checklist_version": 1,
      "feed_policy": "none",
      "inspector": "user:ian",
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2",
      "scheduled_for": "2026-12-06"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Inspection.Scheduled/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Inspection.Scheduled.v1"
}
```

## Inspection.Verified

A recorded inspection was verified by a controller. Stream type `quality.Inspection`.

- CloudEvents type: `tl.core.Inspection.Verified.v1`
- Ledger payload class: `InspectionVerifiedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `feed_policy` | string | yes | Always `none`: no feed card. |
| `record_id` | string | yes | The record. |
| `verified_on` | string or null | no | YYYY-MM-DD. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "feed_policy": "none",
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2",
      "verified_on": "2026-12-07"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Inspection.Verified/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Inspection.Verified.v1"
}
```

## Instrument.Calibrated

An instrument was calibrated. Stream type `quality.Instrument`.

- CloudEvents type: `tl.core.Instrument.Calibrated.v1`
- Ledger payload class: `InstrumentCalibratedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `at` | string | yes | Site midnight of the day, in UTC. |
| `calibrated_on` | string | yes | YYYY-MM-DD. |
| `certificate_file_id` | string or null | no | The certificate file, or null. |
| `certificate_name` | string or null | no | Its file name, or null. |
| `certificate_no` | string or null | no | Certificate number, or null. |
| `corrects_last` | boolean or null | no | Replaces the last calibration. |
| `due_on` | string | yes | YYYY-MM-DD the next calibration is due. |
| `interval_days` | integer | yes | Interval in days that bounds the due date. |
| `lab` | string | yes | Who calibrated it. |
| `note` | string or null | no | Note, or null. |
| `record_id` | string | yes | The instrument. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "at": "2026-12-01T00:00:00Z",
      "calibrated_on": "2026-12-01",
      "certificate_file_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P4",
      "certificate_name": "cert.pdf",
      "certificate_no": "C-7",
      "corrects_last": null,
      "due_on": "2027-12-01",
      "interval_days": 365,
      "lab": "Metrology Ltd",
      "note": null,
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Instrument.Calibrated/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Instrument.Calibrated.v1"
}
```

## Instrument.CalibrationFailed

An instrument failed calibration. Stream type `quality.Instrument`.

- CloudEvents type: `tl.core.Instrument.CalibrationFailed.v1`
- Ledger payload class: `InstrumentCalibrationFailedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `at` | string | yes | Site midnight of the day, in UTC. |
| `certificate_file_id` | string or null | no | The certificate file, or null. |
| `certificate_name` | string or null | no | Its file name, or null. |
| `failed_on` | string | yes | YYYY-MM-DD. |
| `issue_id` | string or null | no | The calibration issue raised with the failure; null when none was. |
| `reason` | string | yes | Why, at most 300 characters. |
| `record_id` | string | yes | The instrument. |
| `severity` | string or null | no | Severity of that issue. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "at": "2026-12-05T00:00:00Z",
      "certificate_file_id": null,
      "certificate_name": null,
      "failed_on": "2026-12-05",
      "reason": "Out of tolerance",
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Instrument.CalibrationFailed/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Instrument.CalibrationFailed.v1"
}
```

## Instrument.Edited

Fields of an instrument changed; null keeps the stored value. Stream type `quality.Instrument`.

- CloudEvents type: `tl.core.Instrument.Edited.v1`
- Ledger payload class: `InstrumentEditedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `at` | string or null | no | When it happened in the field; absent means the recorded time (D19). |
| `instrument_kind` | string or null | no | What it is, or null. |
| `interval_days` | integer or null | no | Days between calibrations, or null. |
| `owner` | string or null | no | Owner, or null. |
| `range_text` | string or null | no | Measuring range, or null. |
| `record_id` | string | yes | The instrument. |
| `serial` | string or null | no | Serial number, or null. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "instrument_kind": null,
      "interval_days": 180,
      "owner": "Acme",
      "range_text": null,
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2",
      "serial": null
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Instrument.Edited/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Instrument.Edited.v1"
}
```

## Instrument.Registered

An instrument was registered. Stream type `quality.Instrument`.

- CloudEvents type: `tl.core.Instrument.Registered.v1`
- Ledger payload class: `InstrumentRegisteredPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `at` | string or null | no | When it happened in the field; absent means the recorded time (D19). |
| `instrument_kind` | string | yes | What it is. |
| `interval_days` | integer | yes | Days between calibrations. |
| `owner` | string or null | no | Owner, or null. |
| `range_text` | string or null | no | Measuring range, or null. |
| `record_id` | string | yes | The instrument. |
| `serial` | string | yes | Serial number. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "instrument_kind": "Torque wrench",
      "interval_days": 365,
      "owner": "Acme",
      "range_text": "20 to 100 Nm",
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2",
      "serial": "TW-100"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Instrument.Registered/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Instrument.Registered.v1"
}
```

## Instrument.Retired

An instrument was retired. Stream type `quality.Instrument`.

- CloudEvents type: `tl.core.Instrument.Retired.v1`
- Ledger payload class: `InstrumentRetiredPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `at` | string or null | no | When it happened in the field; absent means the recorded time (D19). |
| `reason` | string | yes | Why, at most 300 characters. |
| `record_id` | string | yes | The instrument. |
| `retired_on` | string | yes | YYYY-MM-DD. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "reason": "Broken",
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2",
      "retired_on": "2026-12-09"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Instrument.Retired/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Instrument.Retired.v1"
}
```

## IntakeCode.Issued

An intake code was issued. No payload holds the code, only its hash. Stream type `forms.IntakeCode`.

- CloudEvents type: `tl.core.IntakeCode.Issued.v1`
- Ledger payload class: `IntakeCodeIssuedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `code_hash` | string | yes | SHA-256 of the code, 64 lower case hex characters. |
| `context_id` | string | yes | The record the code is about. |
| `context_type` | string | yes | Record type of the context. |
| `controller_role` | string | yes | The role that reviews what arrives. |
| `expires_on` | string | yes | Last day the code works. |
| `feed_policy` | string | yes | Always `none`: no feed card. |
| `heading` | string | yes | The heading the public page shows. |
| `record_id` | string | yes | The intake code. |
| `template_hash` | string | yes | The content hash of that version. |
| `template_id` | string | yes | The template record. |
| `template_version` | integer | yes | The template version. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "code_hash": "abababababababababababababababababababababababababababababababab",
      "context_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P3",
      "context_type": "engineering.Tag",
      "controller_role": "controller",
      "expires_on": "2027-01-31",
      "feed_policy": "none",
      "heading": "Scaffold request",
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2",
      "template_hash": "abababababababababababababababababababababababababababababababab",
      "template_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P3",
      "template_version": 1
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/IntakeCode.Issued/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.IntakeCode.Issued.v1"
}
```

## IntakeCode.Revoked

An intake code was revoked. Stream type `forms.IntakeCode`.

- CloudEvents type: `tl.core.IntakeCode.Revoked.v1`
- Ledger payload class: `IntakeCodeRevokedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `feed_policy` | string | yes | Always `none`: no feed card. |
| `reason` | string | yes | Why it was revoked. |
| `record_id` | string | yes | The intake code. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "feed_policy": "none",
      "reason": "Label lost",
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/IntakeCode.Revoked/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.IntakeCode.Revoked.v1"
}
```

## IntakeItem.Accepted

An intake item was accepted as a command the template names. Stream type `forms.IntakeItem`.

- CloudEvents type: `tl.core.IntakeItem.Accepted.v1`
- Ledger payload class: `IntakeItemAcceptedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `accepted_as` | string | yes | Name of the command it became. |
| `cause_event_id` | string or null | no | The event of the command it became. |
| `feed_policy` | string | yes | Always `none`: no feed card. |
| `on_behalf_of_claim` | any | no | Object `{name, company}` the sender claimed, or null. |
| `record_id` | string | yes | The intake item. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "accepted_as": "SubmitForm",
      "cause_event_id": null,
      "feed_policy": "none",
      "on_behalf_of_claim": {
        "company": "Acme",
        "name": "Sam"
      },
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/IntakeItem.Accepted/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.IntakeItem.Accepted.v1"
}
```

## IntakeItem.Purged

The body of an intake item was purged. Stream type `forms.IntakeItem`.

- CloudEvents type: `tl.core.IntakeItem.Purged.v1`
- Ledger payload class: `IntakeItemPurgedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `feed_policy` | string | yes | Always `none`: no feed card. |
| `purged_at` | string | yes | When it was purged. |
| `record_id` | string | yes | The intake item. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "feed_policy": "none",
      "purged_at": "2026-12-31T00:00:00Z",
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/IntakeItem.Purged/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.IntakeItem.Purged.v1"
}
```

## IntakeItem.Received

An intake submission was received. It carries no typed text: the body is in the operational table. Stream type `forms.IntakeItem`.

- CloudEvents type: `tl.core.IntakeItem.Received.v1`
- Ledger payload class: `IntakeItemReceivedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `body_bytes` | integer | yes | Size of the received body in bytes. |
| `body_mac` | string | yes | MAC of the received body, 64 lower case hex characters. |
| `code_id` | string | yes | The intake code it came through. |
| `feed_policy` | string | yes | Always `none`: no feed card. |
| `item_id` | string | yes | The intake item (the stream id). |
| `received_at` | string | yes | When it was received. |
| `record_id` | string | yes | The intake item. |
| `template_hash` | string | yes | The content hash of that version. |
| `template_id` | string | yes | The template record. |
| `template_version` | integer | yes | The template version. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "body_bytes": 120,
      "body_mac": "abababababababababababababababababababababababababababababababab",
      "code_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P3",
      "feed_policy": "none",
      "item_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2",
      "received_at": "2026-12-01T09:00:00Z",
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2",
      "template_hash": "abababababababababababababababababababababababababababababababab",
      "template_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P3",
      "template_version": 1
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/IntakeItem.Received/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.IntakeItem.Received.v1"
}
```

## IntakeItem.Rejected

An intake item was rejected. Stream type `forms.IntakeItem`.

- CloudEvents type: `tl.core.IntakeItem.Rejected.v1`
- Ledger payload class: `IntakeItemRejectedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `feed_policy` | string | yes | Always `none`: no feed card. |
| `reason` | string | yes | spam, duplicate, not_ours or unclear. |
| `record_id` | string | yes | The intake item. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "feed_policy": "none",
      "reason": "spam",
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/IntakeItem.Rejected/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.IntakeItem.Rejected.v1"
}
```

## IntegrationApp.Disabled

An app was switched off: its endpoints answer 404 and its rules, actions and enrichers do nothing.

- CloudEvents type: `tl.core.IntegrationApp.Disabled.v1`
- Ledger payload class: `IntegrationAppDisabledPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `reason` | string or null | no | Why. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "reason": "contractor offboarded"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/IntegrationApp.Disabled/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.IntegrationApp.Disabled.v1"
}
```

## IntegrationApp.Enabled

An app was switched on: its endpoints, rules, actions and enrichers run again.

- CloudEvents type: `tl.core.IntegrationApp.Enabled.v1`
- Ledger payload class: `IntegrationAppEnabledPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `reason` | string or null | no | Why. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "reason": "contract renewed"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/IntegrationApp.Enabled/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.IntegrationApp.Enabled.v1"
}
```

## IntegrationApp.Registered

An integration app was registered. Its name is the first segment of its inbound paths.

- CloudEvents type: `tl.core.IntegrationApp.Registered.v1`
- Ledger payload class: `IntegrationAppRegisteredPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `app_id` | string | yes | App id. |
| `description` | string or null | no | Description. |
| `enabled` | boolean or null | no | Whether its endpoints, rules, actions and enrichers run. |
| `label` | string | yes | Label. |
| `name` | string | yes | Slug, unique across the ledger. |
| `owner` | string | yes | Owner actor. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "app_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P1",
      "description": "Results from the NDE contractor",
      "enabled": true,
      "label": "Acme NDE",
      "name": "acme-nde",
      "owner": "user:jsmith"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/IntegrationApp.Registered/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.IntegrationApp.Registered.v1"
}
```

## IntegrationApp.Revised

An app's label, description or owner changed.

- CloudEvents type: `tl.core.IntegrationApp.Revised.v1`
- Ledger payload class: `IntegrationAppRevisedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `changes` | any | yes |  |
| `reason` | string or null | no | Why. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "changes": {
        "label": [
          "Acme NDE",
          "Acme NDE results"
        ]
      },
      "reason": "renamed"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/IntegrationApp.Revised/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.IntegrationApp.Revised.v1"
}
```

## InventoryLocation.Defined

A stock location was defined in the project's location tree. Stream type `materials.InventoryLocation`.

- CloudEvents type: `tl.core.InventoryLocation.Defined.v1`
- Ledger payload class: `InventoryLocationDefinedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `code` | string | yes | Location code, the record key. |
| `depth` | integer | yes | Depth in the tree, 0 for the root, at most 5. |
| `kind` | string | yes | project, warehouse, laydown, toolcrib or gang_box (`LocationKind`). |
| `parent_id` | string or null | no | Record id of the parent location; null for the root. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "code": "LAYDOWN-N",
      "depth": 2,
      "kind": "laydown",
      "parent_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/InventoryLocation.Defined/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.InventoryLocation.Defined.v1"
}
```

## InventoryLocation.Retired

A location was retired; the command is refused while stock is held there. Stream type `materials.InventoryLocation`.

- CloudEvents type: `tl.core.InventoryLocation.Retired.v1`
- Ledger payload class: `InventoryLocationRetiredPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `reason` | string | yes | Why the location was retired. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "reason": "Area demobilised"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/InventoryLocation.Retired/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.InventoryLocation.Retired.v1"
}
```

## InventoryLocation.Revised

A location was renamed or its kind changed; only the fields that changed are present. Stream type `materials.InventoryLocation`.

- CloudEvents type: `tl.core.InventoryLocation.Revised.v1`
- Ledger payload class: `InventoryLocationRevisedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `kind` | string or null | no | New kind (`LocationKind`). |
| `title` | string or null | no | New title. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "title": "North laydown"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/InventoryLocation.Revised/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.InventoryLocation.Revised.v1"
}
```

## Isolation.Applied

An isolation was applied. Stream type `permits.Isolation`.

- CloudEvents type: `tl.core.Isolation.Applied.v1`
- Ledger payload class: `IsolationAppliedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `applied_at` | string | yes | When it was applied. |
| `energy` | string | yes | The kind of energy (`EnergyKind`). |
| `feed_policy` | string | yes | Always `none`: permits make no feed card here. |
| `lock_number` | string or null | no | Lock number, or null. |
| `method` | string or null | no | How, or null. |
| `point_record_id` | string or null | no | A tag or equipment record, or null. |
| `point_text` | string | yes | What is isolated. |
| `record_id` | string | yes | The isolation. |
| `tag_number` | string or null | no | Tag number, or null. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "applied_at": "2026-12-01T06:00:00Z",
      "energy": "electrical",
      "feed_policy": "none",
      "lock_number": "L-12",
      "method": "Lock and tag",
      "point_record_id": null,
      "point_text": "Pump P-101 breaker",
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2",
      "tag_number": "T-12"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Isolation.Applied/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Isolation.Applied.v1"
}
```

## Isolation.Removed

An isolation was removed. Stream type `permits.Isolation`.

- CloudEvents type: `tl.core.Isolation.Removed.v1`
- Ledger payload class: `IsolationRemovedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `feed_policy` | string | yes | Always `none`: permits make no feed card here. |
| `record_id` | string | yes | The isolation. |
| `removed_at` | string | yes | When it was removed. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "feed_policy": "none",
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2",
      "removed_at": "2026-12-01T17:00:00Z"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Isolation.Removed/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Isolation.Removed.v1"
}
```

## Isolation.Verified

An applied isolation was verified by a controller. Stream type `permits.Isolation`.

- CloudEvents type: `tl.core.Isolation.Verified.v1`
- Ledger payload class: `IsolationVerifiedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `feed_policy` | string | yes | Always `none`: permits make no feed card here. |
| `record_id` | string | yes | The isolation. |
| `verified_at` | string | yes | When it was verified. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "feed_policy": "none",
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2",
      "verified_at": "2026-12-01T06:20:00Z"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Isolation.Verified/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Isolation.Verified.v1"
}
```

## Issue.Edited

Fields of an issue changed. Stream type `quality.Issue`.

- CloudEvents type: `tl.core.Issue.Edited.v1`
- Ledger payload class: `IssueEditedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `at` | string or null | no | When it happened in the field; absent means the recorded time (D19). |
| `changes` | any | yes |  |
| `feed_policy` | string | yes | Always `none`: no feed card. |
| `record_id` | string | yes | The issue. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "changes": {
        "due_on": [
          null,
          "2026-12-30"
        ]
      },
      "feed_policy": "none",
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Issue.Edited/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Issue.Edited.v1"
}
```

## Issue.Raised

An issue was raised. Stream type `quality.Issue`.

- CloudEvents type: `tl.core.Issue.Raised.v1`
- Ledger payload class: `IssueRaisedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `about_id` | string or null | no | The record it was raised against, or null. |
| `area` | string or null | no | Area, or null. |
| `at` | string or null | no | When it happened in the field; absent means the recorded time (D19). |
| `category` | string or null | no | Category, or null. |
| `due_on` | string or null | no | Due date, or null. |
| `issue_type` | string | yes | The kind. |
| `owner_kind` | string or null | no | person, party or null. |
| `owner_ref` | string or null | no | Account or party id, or null. |
| `raised_by` | string | yes | Actor who raised it. |
| `record_id` | string | yes | The issue. |
| `severity` | string or null | no | Severity, or null. |
| `subject_id` | string or null | no | The root record, or null. |
| `system` | string or null | no | System, or null. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "about_id": null,
      "area": null,
      "category": null,
      "due_on": null,
      "issue_type": "ncr",
      "owner_kind": null,
      "owner_ref": null,
      "raised_by": "user:uma",
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2",
      "severity": "minor",
      "subject_id": null,
      "system": null
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Issue.Raised/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Issue.Raised.v1"
}
```

## Issue.Voided

An issue was voided. Stream type `quality.Issue`. No `feed_policy`: it makes a card on the issue's own stream.

- CloudEvents type: `tl.core.Issue.Voided.v1`
- Ledger payload class: `IssueVoidedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `at` | string or null | no | When it happened in the field; absent means the recorded time (D19). |
| `reason` | string | yes | Why, at most 300 characters. |
| `record_id` | string | yes | The issue. |
| `voided_by` | string | yes | Actor who voided it. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "reason": "Raised twice",
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2",
      "voided_by": "user:uma"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Issue.Voided/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Issue.Voided.v1"
}
```

## Item.ClassSet

The class of an item was set (an act). One event for each item of the subtree; `act_id` names the act that set the subtree.

- CloudEvents type: `tl.core.Item.ClassSet.v1`
- Ledger payload class: `ItemClassSetPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `act_id` | string | yes | The act that set the subtree. |
| `at` | string or null | no | When it happened in the field; absent means the recorded time. |
| `class` | string | yes | internal or restricted. |
| `feed_policy` | string | yes | Always `none`: an item makes no feed card. |
| `reason` | string | yes | Why. |
| `record_id` | string | yes | The item. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "act_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P3",
      "class": "restricted",
      "feed_policy": "none",
      "reason": "client request",
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Item.ClassSet/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Item.ClassSet.v1"
}
```

## Item.Created

An item was created (an act). Stream type `techreg.Item`; `class` is the parent's class at create, null for internal.

- CloudEvents type: `tl.core.Item.Created.v1`
- Ledger payload class: `ItemCreatedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `at` | string or null | no | When it happened in the field; absent means the recorded time. |
| `class` | string or null | no | internal or restricted; null means internal. |
| `credit_qty` | string or null | no | The credit quantity, decimal text, or null. |
| `credit_unit` | string or null | no | The unit of the credit quantity, or null. |
| `feed_policy` | string | yes | Always `none`: an item makes no feed card. |
| `item_type` | string | yes | The kind of item a pack defines. |
| `key` | string | yes | The item key. |
| `key_status` | string or null | no | ok or violation; absent means ok. |
| `local_no` | string or null | no | The part of the key the file or the allocator gave, or null. |
| `origin` | string | yes | created, import or supersede. |
| `pack` | string | yes | The package, name@version. |
| `parent_id` | string or null | no | The parent item, or null. |
| `pattern_code` | string or null | no | The pattern the key was checked against, or null. |
| `record_id` | string | yes | The item. |
| `revision` | string or null | no | The design revision label, or null. |
| `scope_item_id` | string or null | no | The budget line the item belongs to, or null. |
| `source_ref` | string or null | no | The document revision or import run, or null. |
| `tag_id` | string or null | no | The tag the item stands for, or null. |
| `values` | any | no | Object of property set name to values, or null. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "class": null,
      "credit_qty": "1",
      "credit_unit": "count",
      "feed_policy": "none",
      "item_type": "piping.weld",
      "key": "200-1045-01-FW01",
      "local_no": "FW01",
      "origin": "created",
      "pack": "co.acme.techreg.piping@1.0.0",
      "parent_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P3",
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2",
      "revision": null,
      "scope_item_id": null,
      "source_ref": null,
      "tag_id": null,
      "values": null
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Item.Created/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Item.Created.v1"
}
```

## Item.ReconfigFlagged

The traveler of an item no longer matches its configuration inputs (a fact, written by the server).

- CloudEvents type: `tl.core.Item.ReconfigFlagged.v1`
- Ledger payload class: `ItemReconfigFlaggedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `at` | string or null | no | When it happened in the field; absent means the recorded time. |
| `feed_policy` | string | yes | Always `none`: an item makes no feed card. |
| `inputs` | any | yes |  |
| `record_id` | string | yes | The item. |
| `traveler_id` | string | yes | The traveler. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "feed_policy": "none",
      "inputs": [
        "psets.weld.pwht_required"
      ],
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2",
      "traveler_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P3"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Item.ReconfigFlagged/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Item.ReconfigFlagged.v1"
}
```

## Item.Revised

An item was revised (an act): the design revision label and the fields that changed, each as `[before, after]`. `parent_id` is never a changed field.

- CloudEvents type: `tl.core.Item.Revised.v1`
- Ledger payload class: `ItemRevisedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `at` | string or null | no | When it happened in the field; absent means the recorded time. |
| `changes` | any | yes |  |
| `feed_policy` | string | yes | Always `none`: an item makes no feed card. |
| `record_id` | string | yes | The item. |
| `revision` | string | yes | The design revision label after the change. |
| `source_ref` | string or null | no | The document revision or import run, or null. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "changes": {
        "credit_qty": [
          "4",
          "6"
        ]
      },
      "feed_policy": "none",
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2",
      "revision": "D",
      "source_ref": null
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Item.Revised/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Item.Revised.v1"
}
```

## Item.SampleSelected

An item was selected for an examination (an act).

- CloudEvents type: `tl.core.Item.SampleSelected.v1`
- Ledger payload class: `ItemSampleSelectedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `at` | string or null | no | When it happened in the field; absent means the recorded time. |
| `exam` | string | yes | rt, ut, mt, pt or vt. |
| `feed_policy` | string | yes | Always `none`: an item makes no feed card. |
| `lot` | string or null | no | The lot, or null. |
| `reason` | string | yes | random, penalty or full. |
| `record_id` | string | yes | The item. |
| `rule` | string or null | no | The pack rule id, or null. |
| `trigger` | string or null | no | The reject event id of a penalty, or null. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "exam": "rt",
      "feed_policy": "none",
      "lot": "J. Lee",
      "reason": "random",
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2",
      "rule": "rt-by-class",
      "trigger": null
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Item.SampleSelected/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Item.SampleSelected.v1"
}
```

## Item.Superseded

An item was superseded by another (an act). The new item's `Item.Created` copies this item's class.

- CloudEvents type: `tl.core.Item.Superseded.v1`
- Ledger payload class: `ItemSupersededPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `at` | string or null | no | When it happened in the field; absent means the recorded time. |
| `by_item_id` | string | yes | The item that replaces it. |
| `feed_policy` | string | yes | Always `none`: an item makes no feed card. |
| `reason` | string | yes | Why: a key change, a move or a cut-out. |
| `record_id` | string | yes | The superseded item. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "by_item_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P3",
      "feed_policy": "none",
      "reason": "key change",
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Item.Superseded/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Item.Superseded.v1"
}
```

## Item.Voided

An item was voided (an act).

- CloudEvents type: `tl.core.Item.Voided.v1`
- Ledger payload class: `ItemVoidedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `at` | string or null | no | When it happened in the field; absent means the recorded time. |
| `feed_policy` | string | yes | Always `none`: an item makes no feed card. |
| `reason` | string | yes | Why. |
| `record_id` | string | yes | The item. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "feed_policy": "none",
      "reason": "entered twice",
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Item.Voided/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Item.Voided.v1"
}
```

## ItemMaster.Defined

An item was defined in the company item library. Stream type `materials.ItemMaster`.

- CloudEvents type: `tl.core.ItemMaster.Defined.v1`
- Ledger payload class: `ItemMasterDefinedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `base_uom` | string | yes | Base unit of measure (`StockUom` of the materials edition). |
| `category` | string | yes | Item category (`ItemCategory` of the materials edition). |
| `code` | string | yes | Item code, the record key. |
| `consumable` | boolean | yes | True for an item issued against a cost code and never returned to stock. |
| `material_code` | string or null | no | Material code (`MaterialCode`); null when none. |
| `rating_text` | string or null | no | Rating or class as the catalogue words it (`150#`); null when none. |
| `size_text` | string or null | no | Size as the catalogue words it (`6 in`); null when none. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "base_uom": "EA",
      "category": "valve",
      "code": "VLV-GATE-6-150",
      "consumable": false,
      "material_code": "A105",
      "rating_text": "150#",
      "size_text": "6 in"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/ItemMaster.Defined/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.ItemMaster.Defined.v1"
}
```

## ItemMaster.Retired

An item was retired from the library; projects keep their copies. Stream type `materials.ItemMaster`.

- CloudEvents type: `tl.core.ItemMaster.Retired.v1`
- Ledger payload class: `ItemMasterRetiredPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `reason` | string | yes | Why the item was retired. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "reason": "Superseded by VLV-GATE-6-300"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/ItemMaster.Retired/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.ItemMaster.Retired.v1"
}
```

## ItemMaster.Revised

An item of the library was revised; only the fields that changed are present. Stream type `materials.ItemMaster`.

- CloudEvents type: `tl.core.ItemMaster.Revised.v1`
- Ledger payload class: `ItemMasterRevisedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `base_uom` | string or null | no | Base unit of measure (`StockUom` of the materials edition). |
| `category` | string or null | no | Item category (`ItemCategory` of the materials edition). |
| `code` | string or null | no | Item code, the record key. |
| `consumable` | boolean or null | no | True for an item issued against a cost code and never returned to stock. |
| `material_code` | string or null | no | Material code (`MaterialCode`); null when none. |
| `rating_text` | string or null | no | Rating or class as the catalogue words it (`150#`); null when none. |
| `size_text` | string or null | no | Size as the catalogue words it (`6 in`); null when none. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "rating_text": "300#"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/ItemMaster.Revised/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.ItemMaster.Revised.v1"
}
```

## Link.Accepted

A suggested link was accepted and is now active.

- CloudEvents type: `tl.core.Link.Accepted.v1`
- Ledger payload class: `LinkAcceptedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `note` | string or null | no | Free-text note. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "note": "Confirmed on site"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Link.Accepted/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Link.Accepted.v1"
}
```

## Link.Added

A link between two records became active.

- CloudEvents type: `tl.core.Link.Added.v1`
- Ledger payload class: `LinkAddedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `confidence` | number or null | no | Confidence of a suggested link, 0 to 1. |
| `from_ref` | string | yes | Record id at the start of the link. |
| `note` | string or null | no | Free-text note. |
| `pin` | string or null | no | Revision the link is pinned to; null for a floating link. |
| `relation` | string | yes | Relation code. |
| `source` | string or null | no | Who or what made the link: manual, rule, ai or import. |
| `to_ref` | string | yes | Record id at the end of the link. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "confidence": null,
      "from_ref": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "note": null,
      "pin": null,
      "relation": "raised_against",
      "source": "manual",
      "to_ref": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P6"
    },
    "links": [
      {
        "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P6",
        "rel": "raised_against"
      }
    ],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Link.Added/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Link.Added.v1"
}
```

## Link.Declined

A suggested link was declined; it will not be suggested again.

- CloudEvents type: `tl.core.Link.Declined.v1`
- Ledger payload class: `LinkDeclinedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `reason` | string or null | no | Why it was declined. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "reason": "Different valve"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Link.Declined/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Link.Declined.v1"
}
```

## Link.Flagged

A link was flagged stale or broken.

- CloudEvents type: `tl.core.Link.Flagged.v1`
- Ledger payload class: `LinkFlaggedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `reason` | string or null | no | Why it was flagged. |
| `status` | string | yes | stale or broken. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "reason": "revision B issued",
      "status": "stale"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Link.Flagged/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Link.Flagged.v1"
}
```

## Link.Repinned

The pin of a link was set to another revision.

- CloudEvents type: `tl.core.Link.Repinned.v1`
- Ledger payload class: `LinkRepinnedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `pin` | string or null | no | The new pin; null makes the link floating. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "pin": "B"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Link.Repinned/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Link.Repinned.v1"
}
```

## Link.Retracted

A link was retracted. Its row and history stay.

- CloudEvents type: `tl.core.Link.Retracted.v1`
- Ledger payload class: `LinkRetractedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `reason` | string or null | no | Why it was retracted. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "reason": "Wrong record"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Link.Retracted/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Link.Retracted.v1"
}
```

## Link.Suggested

A link was suggested and waits for a person to accept or decline.

- CloudEvents type: `tl.core.Link.Suggested.v1`
- Ledger payload class: `LinkSuggestedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `confidence` | number or null | no | Confidence, 0 to 1. |
| `from_ref` | string | yes | Record id at the start of the link. |
| `note` | string or null | no | Free-text note. |
| `pin` | string or null | no | Revision the link is pinned to. |
| `relation` | string | yes | Relation code. |
| `source` | string or null | no | Origin of the suggestion: rule, ai or import. |
| `to_ref` | string | yes | Record id at the end of the link. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "confidence": 0.82,
      "from_ref": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "note": null,
      "pin": null,
      "relation": "references",
      "source": "ai",
      "to_ref": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P6"
    },
    "links": [
      {
        "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P6",
        "rel": "references"
      }
    ],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Link.Suggested/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Link.Suggested.v1"
}
```

## Link.Verified

A person verified an active link.

- CloudEvents type: `tl.core.Link.Verified.v1`
- Ledger payload class: `LinkVerifiedPayload`
- Version: 1

### Payload fields

No fields.

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {},
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Link.Verified/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Link.Verified.v1"
}
```

## LoadRun.Bronzed

The rows were copied, as they are, to the lake bronze table of the system and table. Every reader of the lake can read the copy, so this is a step of its own that an administrator takes.

- CloudEvents type: `tl.core.LoadRun.Bronzed.v1`
- Ledger payload class: `LoadRunBronzedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `bronze_rows` | integer | yes | Rows written to the lake bronze table. |
| `include_confidential` | boolean or null | no | True: the administrator said the copy may hold rows of confidential records. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "bronze_rows": 40
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/LoadRun.Bronzed/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.LoadRun.Bronzed.v1"
}
```

## LoadRun.Compensated

The records the load created were taken back, by the ids the load recorded.

- CloudEvents type: `tl.core.LoadRun.Compensated.v1`
- Ledger payload class: `LoadRunCompensatedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `correlation_id` | string | yes | The correlation id of the compensation. |
| `reversed` | integer | yes | Records reversed. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "correlation_id": "load:01J9Z6Q4W3X2Y1V0T9S8R7Q6P7",
      "reversed": 39
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/LoadRun.Compensated/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.LoadRun.Compensated.v1"
}
```

## LoadRun.Extracted

The rows of the file were read in the resource envelope and stored.

- CloudEvents type: `tl.core.LoadRun.Extracted.v1`
- Ledger payload class: `LoadRunExtractedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `column_count` | integer | yes | Columns. |
| `extracted_file_id` | string | yes | The stored rows. |
| `extracted_sha256` | string | yes | SHA-256 of the stored rows. |
| `extractor` | string | yes | The extractor that read the file. |
| `row_count` | integer | yes | Data rows. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "column_count": 8,
      "extracted_file_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P1",
      "extracted_sha256": "1111111111111111111111111111111111111111111111111111111111111111",
      "extractor": "tabular",
      "row_count": 40
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/LoadRun.Extracted/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.LoadRun.Extracted.v1"
}
```

## LoadRun.Failed

A stage failed; the run stays in its state and says why (fixed text, no value of the file).

- CloudEvents type: `tl.core.LoadRun.Failed.v1`
- Ledger payload class: `LoadRunFailedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `code` | string | yes | A fixed code. |
| `message` | string | yes | Fixed text. |
| `stage` | string | yes | extract, profile, plan, load or reconcile. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "code": "extraction_limit",
      "message": "The file is too large or too complex to read.",
      "stage": "extract"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/LoadRun.Failed/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.LoadRun.Failed.v1"
}
```

## LoadRun.Loaded

The load wrote records through the module commands, as one correlated batch.

- CloudEvents type: `tl.core.LoadRun.Loaded.v1`
- Ledger payload class: `LoadRunLoadedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `correlation_id` | string | yes | The correlation id of the load. |
| `loaded_count` | integer | yes | Records created. |
| `record_ids` | array | yes | Ids of the records created, in file order. |
| `skipped_existing` | integer | yes | Rows left alone because their key exists. |
| `skipped_invalid` | integer | yes | Rows left out because they cannot be loaded. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "correlation_id": "load:01J9Z6Q4W3X2Y1V0T9S8R7Q6P3",
      "loaded_count": 1,
      "record_ids": [
        "01J9Z6Q4W3X2Y1V0T9S8R7Q6P4"
      ],
      "skipped_existing": 0,
      "skipped_invalid": 0
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/LoadRun.Loaded/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.LoadRun.Loaded.v1"
}
```

## LoadRun.Opened

A load run was opened for a file.

- CloudEvents type: `tl.core.LoadRun.Opened.v1`
- Ledger payload class: `LoadRunOpenedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `confidentiality` | string or null | no | The class of the run: internal or restricted. |
| `loader` | string | yes | The loader. |
| `opened_by` | string | yes | The administrator. |
| `run_number` | integer | yes | The number of the run. |
| `source_name` | string or null | no | Display name of the file. |
| `source_sha256` | string or null | no | SHA-256 of the file. |
| `source_size` | integer or null | no | Size of the file in bytes. |
| `source_system` | string | yes | The legacy system. |
| `source_table` | string | yes | The table or list. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "loader": "dms-register",
      "opened_by": "user:admin",
      "run_number": 1,
      "source_name": "register.csv",
      "source_sha256": "0000000000000000000000000000000000000000000000000000000000000000",
      "source_size": 1200,
      "source_system": "dms",
      "source_table": "register"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/LoadRun.Opened/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.LoadRun.Opened.v1"
}
```

## LoadRun.Planned

The rows were mapped and a dry run counted what a load would do.

- CloudEvents type: `tl.core.LoadRun.Planned.v1`
- Ledger payload class: `LoadRunPlannedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `mapping_name` | string | yes | The mapping template. |
| `mapping_sha256` | string | yes | SHA-256 of the mapping template text. |
| `plan_existing` | integer | yes | Rows whose key exists. |
| `plan_invalid` | integer | yes | Rows that cannot be loaded. |
| `plan_new` | integer | yes | Rows that would be created. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "mapping_name": "dms-register",
      "mapping_sha256": "3333333333333333333333333333333333333333333333333333333333333333",
      "plan_existing": 0,
      "plan_invalid": 1,
      "plan_new": 39
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/LoadRun.Planned/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.LoadRun.Planned.v1"
}
```

## LoadRun.Profiled

The rows were profiled: columns, value shapes, keys and repeats.

- CloudEvents type: `tl.core.LoadRun.Profiled.v1`
- Ledger payload class: `LoadRunProfiledPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `profile_file_id` | string | yes | The stored profile. |
| `profile_sha256` | string | yes | SHA-256 of the stored profile. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "profile_file_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2",
      "profile_sha256": "2222222222222222222222222222222222222222222222222222222222222222"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/LoadRun.Profiled/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.LoadRun.Profiled.v1"
}
```

## LoadRun.Reconciled

The load was compared with the file; the report is stored and registered as a document.

- CloudEvents type: `tl.core.LoadRun.Reconciled.v1`
- Ledger payload class: `LoadRunReconciledPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `mismatches` | integer | yes | Differences found. |
| `report_document_id` | string or null | no | The document that registers the report. |
| `report_file_id` | string | yes | The stored report. |
| `report_sha256` | string | yes | SHA-256 of the stored report. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "mismatches": 0,
      "report_document_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "report_file_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P6",
      "report_sha256": "4444444444444444444444444444444444444444444444444444444444444444"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/LoadRun.Reconciled/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.LoadRun.Reconciled.v1"
}
```

## LoadRun.Voided

The run was abandoned before it loaded anything.

- CloudEvents type: `tl.core.LoadRun.Voided.v1`
- Ledger payload class: `LoadRunVoidedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `reason` | string | yes | Why. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "reason": "Wrong file."
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/LoadRun.Voided/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.LoadRun.Voided.v1"
}
```

## MTO.Defined

A material take-off was published from a derived document. Stream type `materials.MTO`.

- CloudEvents type: `tl.core.MTO.Defined.v1`
- Ledger payload class: `MTODefinedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `derived_document_id` | string | yes | Record id of the derived document the take-off came from. |
| `line_count` | integer | yes | Number of lines published. |
| `revision_id` | string | yes | Record id of the document revision. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "derived_document_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P8",
      "line_count": 14,
      "revision_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/MTO.Defined/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.MTO.Defined.v1"
}
```

## MTOLine.Assigned

A take-off line was assigned to a work package. Stream type `materials.MTOLine`.

- CloudEvents type: `tl.core.MTOLine.Assigned.v1`
- Ledger payload class: `MTOLineAssignedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `work_package_id` | string | yes | Record id of the work package. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "work_package_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P1"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/MTOLine.Assigned/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.MTOLine.Assigned.v1"
}
```

## MTOLine.Defined

One line of a take-off was published. Stream type `materials.MTOLine`.

- CloudEvents type: `tl.core.MTOLine.Defined.v1`
- Ledger payload class: `MTOLineDefinedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `line_no` | integer | yes | Line number within the take-off. |
| `mto_id` | string | yes | Record id of the take-off. |
| `project_item_id` | string | yes | Record id of the project item. |
| `qty` | string | yes | Quantity required, decimal text. |
| `tag_id` | string or null | no | Record id of the tag the line is for; null when none. |
| `uom` | string | yes | Unit of measure (`StockUom`). |
| `work_package_id` | string or null | no | Record id of the construction or installation work package; null when none. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "line_no": 1,
      "mto_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P1",
      "project_item_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P3",
      "qty": "6.000",
      "tag_id": null,
      "uom": "EA",
      "work_package_id": null
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/MTOLine.Defined/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.MTOLine.Defined.v1"
}
```

## Model.Registered

A model was registered. Stream type `models.Model`.

- CloudEvents type: `tl.core.Model.Registered.v1`
- Ledger payload class: `ModelRegisteredPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `document_id` | string or null | no | The document when stored; null when external. |
| `feed_policy` | string | yes | Always `none`: a model record makes no feed card. |
| `record_id` | string | yes | The model. |
| `storage` | string | yes | stored or external. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "document_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P3",
      "feed_policy": "none",
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2",
      "storage": "stored"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Model.Registered/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Model.Registered.v1"
}
```

## Model.Retired

A model was taken out of use. Stream type `models.Model`.

- CloudEvents type: `tl.core.Model.Retired.v1`
- Ledger payload class: `ModelRetiredPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `feed_policy` | string | yes | Always `none`: a model record makes no feed card. |
| `reason` | string | yes | Why it was retired. |
| `record_id` | string | yes | The model. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "feed_policy": "none",
      "reason": "Superseded by the issued-for-construction model",
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Model.Retired/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Model.Retired.v1"
}
```

## ModelRevision.Added

An external model got an address. Stream type `models.ModelRevision`.

- CloudEvents type: `tl.core.ModelRevision.Added.v1`
- Ledger payload class: `ModelRevisionAddedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `feed_policy` | string | yes | Always `none`: a model record makes no feed card. |
| `locator` | string | yes | The https address. |
| `model_id` | string | yes | The model. |
| `note` | string or null | no | What changed, or null. |
| `record_id` | string | yes | The revision. |
| `seq` | integer | yes | Sequence number in the model, from 1. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "feed_policy": "none",
      "locator": "https://files.example.com/plant/unit-1.ifc",
      "model_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2",
      "note": null,
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P4",
      "seq": 1
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/ModelRevision.Added/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.ModelRevision.Added.v1"
}
```

## Numbering.Allocated

A number was allocated from a counter.

- CloudEvents type: `tl.core.Numbering.Allocated.v1`
- Ledger payload class: `NumberingAllocatedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `key` | string | yes | The key built. |
| `pattern` | string | yes | Numbering pattern id. |
| `prefix` | string or null | no | The key without its sequence. |
| `record_id` | string or null | no | The record the number was allocated for. |
| `record_type` | string or null | no | Record type. |
| `sequence` | integer | yes | The sequence number. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "key": "P123-REC-0001",
      "pattern": "rec",
      "prefix": "P123-REC-",
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "record_type": "core.Record",
      "sequence": 1
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Numbering.Allocated/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Numbering.Allocated.v1"
}
```

## POLineRef.Defined

A purchase order line was mirrored into the project. Stream type `materials.POLineRef`.

- CloudEvents type: `tl.core.POLineRef.Defined.v1`
- Ledger payload class: `POLineRefDefinedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `line_no` | integer | yes | Line number on the purchase order. |
| `po_number` | string | yes | Purchase order number, at most 30 characters. |
| `project_item_id` | string | yes | Record id of the project item ordered. |
| `promised_date` | string or null | no | ISO date the supplier promised; null when none. |
| `qty_ordered` | string | yes | Quantity ordered, decimal text. |
| `supplier_text` | string | yes | Supplier name as the order words it, at most 120 characters. |
| `uom` | string | yes | Unit of measure (`StockUom`). |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "line_no": 10,
      "po_number": "PO-4500",
      "project_item_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P3",
      "promised_date": "2026-12-01",
      "qty_ordered": "40.000",
      "supplier_text": "Acme Valves",
      "uom": "EA"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/POLineRef.Defined/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.POLineRef.Defined.v1"
}
```

## POLineRef.Updated

The mirror of a purchase order line changed; only the fields that changed are present. Stream type `materials.POLineRef`.

- CloudEvents type: `tl.core.POLineRef.Updated.v1`
- Ledger payload class: `POLineRefUpdatedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `promised_date` | string or null | no | New promised date (ISO). |
| `qty_ordered` | string or null | no | New quantity ordered, decimal text. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "promised_date": "2026-12-15"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/POLineRef.Updated/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.POLineRef.Updated.v1"
}
```

## PWPRef.Defined

A procurement work package of the owner was recorded.

- CloudEvents type: `tl.core.PWPRef.Defined.v1`
- Ledger payload class: `PWPRefDefinedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `actual_date` | string or null | no | YYYY-MM-DD, or null. |
| `constraint_source` | boolean | yes | True when the package can hold back field work. |
| `forecast_date` | string or null | no | YYYY-MM-DD, or null. |
| `package_no` | string | yes | The package number as the owner writes it. |
| `source_system` | string or null | no | The owner's system, or null. |
| `status_text` | string or null | no | The status in the owner's words, or null. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "actual_date": null,
      "constraint_source": true,
      "forecast_date": "2026-11-20",
      "package_no": "PWP-0042",
      "source_system": "Owner portal",
      "status_text": "In review"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/PWPRef.Defined/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.PWPRef.Defined.v1"
}
```

## PWPRef.Updated

The status, dates or constraint flag of a procurement package changed.

- CloudEvents type: `tl.core.PWPRef.Updated.v1`
- Ledger payload class: `PWPRefUpdatedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `changes` | any | yes |  |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "changes": {
        "status_text": [
          "In review",
          "Approved"
        ]
      }
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/PWPRef.Updated/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.PWPRef.Updated.v1"
}
```

## Party.ContactAdded

A contact was added to a party.

- CloudEvents type: `tl.core.Party.ContactAdded.v1`
- Ledger payload class: `PartyContactAddedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `domain` | string or null | no | Domain code; null for every domain. |
| `email` | string or null | no | Lower-case email. |
| `is_authorised` | boolean | yes | True for an authorised representative. |
| `name` | string | yes | The person's name. |
| `position` | integer | yes | Position among the party's contacts. |
| `title` | string or null | no | Job title. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "domain": null,
      "email": "lee@meridian.example",
      "is_authorised": false,
      "name": "Lee Wong",
      "position": 2,
      "title": "Planner"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Party.ContactAdded/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Party.ContactAdded.v1"
}
```

## Party.ContactEnded

A contact was ended.

- CloudEvents type: `tl.core.Party.ContactEnded.v1`
- Ledger payload class: `PartyContactEndedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `position` | integer | yes | Position of the contact. |
| `reason` | string or null | no | Why. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "position": 2,
      "reason": "Left the project"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Party.ContactEnded/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Party.ContactEnded.v1"
}
```

## Party.Defined

A party was entered, with its first contacts.

- CloudEvents type: `tl.core.Party.Defined.v1`
- Ledger payload class: `PartyDefinedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `code` | string | yes | The party code. |
| `contacts` | any | yes |  |
| `email_domains` | any | yes |  |
| `project_role` | string | yes | client, engineer, contractor, subcontractor, supplier, authority, internal or other. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "code": "CLIENT",
      "contacts": [
        {
          "domain": null,
          "email": "pm@meridian.example",
          "is_authorised": true,
          "name": "Dana Cole",
          "title": "Project manager"
        }
      ],
      "email_domains": [
        "meridian.example"
      ],
      "project_role": "client"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Party.Defined/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Party.Defined.v1"
}
```

## Party.Retired

A party was retired.

- CloudEvents type: `tl.core.Party.Retired.v1`
- Ledger payload class: `PartyRetiredPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `reason` | string | yes | Why. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "reason": "Contract complete"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Party.Retired/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Party.Retired.v1"
}
```

## PathOfConstruction.Defined

The path of construction was defined (version 1).

- CloudEvents type: `tl.core.PathOfConstruction.Defined.v1`
- Ledger payload class: `PathOfConstructionDefinedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `feed_policy` | string | yes | The feed policy the handler fixed when it wrote the event; always "none" (no feed card). |
| `steps` | any | yes |  |
| `version` | integer | yes | 1. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "feed_policy": "none",
      "steps": [
        {
          "cwa_code": "A1",
          "cwa_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P7",
          "reason_code": null
        }
      ],
      "version": 1
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/PathOfConstruction.Defined/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.PathOfConstruction.Defined.v1"
}
```

## PathOfConstruction.Resequenced

A CWA was moved in the path; the event holds the full new list.

- CloudEvents type: `tl.core.PathOfConstruction.Resequenced.v1`
- Ledger payload class: `PathOfConstructionResequencedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `feed_policy` | string | yes | The feed policy the handler fixed when it wrote the event; always "none" (no feed card). |
| `note` | string or null | no | Free text, or null. |
| `reason_code` | string | yes | Code of the code list `PathReason`. |
| `steps` | any | yes |  |
| `version` | integer | yes | The new version, the earlier one plus 1. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "feed_policy": "none",
      "note": null,
      "reason_code": "Access",
      "steps": [
        {
          "cwa_code": "A2",
          "cwa_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P8",
          "reason_code": "Access"
        },
        {
          "cwa_code": "A1",
          "cwa_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P7",
          "reason_code": null
        }
      ],
      "version": 2
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/PathOfConstruction.Resequenced/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.PathOfConstruction.Resequenced.v1"
}
```

## Permit.Approved

A requested permit was approved by a controller. Stream type `permits.Permit`.

- CloudEvents type: `tl.core.Permit.Approved.v1`
- Ledger payload class: `PermitApprovedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `at` | string or null | no | When it happened in the field; absent means the recorded time (D19). |
| `feed_policy` | string | yes | Always `none`: permits make no feed card here. |
| `record_id` | string | yes | The permit. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "feed_policy": "none",
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Permit.Approved/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Permit.Approved.v1"
}
```

## Permit.Cancelled

A requested or approved permit was cancelled. Stream type `permits.Permit`.

- CloudEvents type: `tl.core.Permit.Cancelled.v1`
- Ledger payload class: `PermitCancelledPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `at` | string or null | no | When it happened in the field; absent means the recorded time (D19). |
| `feed_policy` | string | yes | Always `none`: permits make no feed card here. |
| `reason` | string | yes | Why it was cancelled. |
| `record_id` | string | yes | The permit. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "feed_policy": "none",
      "reason": "Work moved",
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Permit.Cancelled/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Permit.Cancelled.v1"
}
```

## Permit.Closed

The permit authority closed a handed-back permit. Stream type `permits.Permit`.

- CloudEvents type: `tl.core.Permit.Closed.v1`
- Ledger payload class: `PermitClosedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `at` | string or null | no | When it happened in the field; absent means the recorded time (D19). |
| `feed_policy` | string | yes | Always `none`: permits make no feed card here. |
| `record_id` | string | yes | The permit. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "feed_policy": "none",
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Permit.Closed/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Permit.Closed.v1"
}
```

## Permit.HandedBack

The holder handed the permit back with a note that the site is safe. Stream type `permits.Permit`.

- CloudEvents type: `tl.core.Permit.HandedBack.v1`
- Ledger payload class: `PermitHandedBackPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `answers` | any | no | The answers of the stage form that are not typed fields, a list of `{q, value, note}` (at most 20), or absent. |
| `at` | string or null | no | When it happened in the field; absent means the recorded time (D19). |
| `feed_policy` | string | yes | Always `none`: permits make no feed card here. |
| `form_pin` | any | no | The pin of the hand-back form the answers were given to: `{form_code, version, template_hash}`, or absent. |
| `note` | string | yes | The hand-back note. |
| `record_id` | string | yes | The permit. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "feed_policy": "none",
      "note": "Site clear",
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Permit.HandedBack/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Permit.HandedBack.v1"
}
```

## Permit.IsolationLinked

An isolation was linked to the permit. Stream type `permits.Permit`.

- CloudEvents type: `tl.core.Permit.IsolationLinked.v1`
- Ledger payload class: `PermitIsolationLinkedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `at` | string or null | no | When it happened in the field; absent means the recorded time (D19). |
| `feed_policy` | string | yes | Always `none`: permits make no feed card here. |
| `isolation_id` | string | yes | The isolation. |
| `record_id` | string | yes | The permit. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "feed_policy": "none",
      "isolation_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2",
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Permit.IsolationLinked/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Permit.IsolationLinked.v1"
}
```

## Permit.IsolationUnlinked

An isolation was unlinked from the permit. Stream type `permits.Permit`.

- CloudEvents type: `tl.core.Permit.IsolationUnlinked.v1`
- Ledger payload class: `PermitIsolationUnlinkedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `at` | string or null | no | When it happened in the field; absent means the recorded time (D19). |
| `feed_policy` | string | yes | Always `none`: permits make no feed card here. |
| `isolation_id` | string | yes | The isolation. |
| `record_id` | string | yes | The permit. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "feed_policy": "none",
      "isolation_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2",
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Permit.IsolationUnlinked/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Permit.IsolationUnlinked.v1"
}
```

## Permit.Issued

An approved permit was issued and is Active. Stream type `permits.Permit`.

- CloudEvents type: `tl.core.Permit.Issued.v1`
- Ledger payload class: `PermitIssuedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `feed_policy` | string | yes | Always `none`: permits make no feed card here. |
| `issued_at` | string | yes | When it was issued. |
| `precautions` | any | yes |  |
| `record_id` | string | yes | The permit. |
| `valid_until` | string | yes | End of validity. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "feed_policy": "none",
      "issued_at": "2026-12-01T06:30:00Z",
      "precautions": [
        {
          "id": "fire_watch",
          "text": "Fire watch named"
        }
      ],
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2",
      "valid_until": "2026-12-01T18:00:00Z"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Permit.Issued/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Permit.Issued.v1"
}
```

## Permit.Lapsed

The daily-and-shift job flagged an active permit whose validity passed (job only). Stream type `permits.Permit`.

- CloudEvents type: `tl.core.Permit.Lapsed.v1`
- Ledger payload class: `PermitLapsedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `at` | string or null | no | When it happened in the field; absent means the recorded time (D19). |
| `feed_policy` | string | yes | Always `none`: permits make no feed card here. |
| `record_id` | string | yes | The permit. |
| `valid_until` | string | yes | The `valid_until` that passed. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "feed_policy": "none",
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2",
      "valid_until": "2026-12-01T18:00:00Z"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Permit.Lapsed/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Permit.Lapsed.v1"
}
```

## Permit.Rejected

A requested permit was rejected. Stream type `permits.Permit`.

- CloudEvents type: `tl.core.Permit.Rejected.v1`
- Ledger payload class: `PermitRejectedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `at` | string or null | no | When it happened in the field; absent means the recorded time (D19). |
| `feed_policy` | string | yes | Always `none`: permits make no feed card here. |
| `reason` | string | yes | Why it was rejected. |
| `record_id` | string | yes | The permit. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "feed_policy": "none",
      "reason": "Not this week",
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Permit.Rejected/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Permit.Rejected.v1"
}
```

## Permit.Requested

A permit was asked for. Stream type `permits.Permit`.

- CloudEvents type: `tl.core.Permit.Requested.v1`
- Ledger payload class: `PermitRequestedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `answers` | any | no | The answers of the stage form that are not typed fields, a list of `{q, value, note}` (at most 20), or absent. |
| `area` | string or null | no | Area, or null. |
| `at` | string or null | no | When it happened in the field; absent means the recorded time (D19). |
| `feed_policy` | string | yes | Always `none`: permits make no feed card here. |
| `for_record_id` | string or null | no | The record the work belongs to, or null. |
| `holder` | string or null | no | The permit holder, or null. |
| `kind_package` | string | yes | The schema package the kind was read from. |
| `kind_version` | string | yes | The version of that package, pinned on the permit. |
| `location_text` | string or null | no | Where the work is, or null. |
| `needed_from` | string or null | no | YYYY-MM-DD, or null. |
| `needed_until` | string or null | no | YYYY-MM-DD, or null. |
| `permit_kind` | string | yes | The kind code (a `permits.kinds` entry of the package named next). |
| `record_id` | string | yes | The permit. |
| `request_pin` | any | no | The pin of the request form the answers were given to: `{form_code, version, template_hash}`, or absent. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "area": "A1",
      "feed_policy": "none",
      "for_record_id": null,
      "holder": "Rob",
      "kind_package": "co.throughline.permits",
      "kind_version": "1.0.0",
      "location_text": "Pump room",
      "needed_from": "2026-12-01",
      "needed_until": "2026-12-01",
      "permit_kind": "hot_work",
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Permit.Requested/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Permit.Requested.v1"
}
```

## Permit.Resumed

A suspended permit was resumed by the permit authority. Stream type `permits.Permit`.

- CloudEvents type: `tl.core.Permit.Resumed.v1`
- Ledger payload class: `PermitResumedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `at` | string | yes | When it was resumed. |
| `feed_policy` | string | yes | Always `none`: permits make no feed card here. |
| `record_id` | string | yes | The permit. |
| `valid_until` | string | yes | New end of validity. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "at": "2026-12-01T10:00:00Z",
      "feed_policy": "none",
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2",
      "valid_until": "2026-12-01T18:00:00Z"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Permit.Resumed/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Permit.Resumed.v1"
}
```

## Permit.Revalidated

The holder confirmed conditions are unchanged for the next shift. Stream type `permits.Permit`.

- CloudEvents type: `tl.core.Permit.Revalidated.v1`
- Ledger payload class: `PermitRevalidatedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `at` | string | yes | When it was revalidated. |
| `feed_policy` | string | yes | Always `none`: permits make no feed card here. |
| `record_id` | string | yes | The permit. |
| `valid_until` | string | yes | New end of validity. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "at": "2026-12-01T18:00:00Z",
      "feed_policy": "none",
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2",
      "valid_until": "2026-12-02T06:00:00Z"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Permit.Revalidated/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Permit.Revalidated.v1"
}
```

## Permit.SignedOn

A person signed on to an Active permit for a shift (the person's own act, recorded and shown; it counts toward no guard). Stream type `permits.Permit`.

- CloudEvents type: `tl.core.Permit.SignedOn.v1`
- Ledger payload class: `PermitSignedOnPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `answers` | any | no | The answers of the stage form that are not typed fields, a list of `{q, value, note}` (at most 20), or absent. |
| `at` | string or null | no | When the person signed on. |
| `feed_policy` | string | yes | Always `none`: permits make no feed card here. |
| `form_pin` | any | no | The pin of the sign-on form the answers were given to: `{form_code, version, template_hash}`, or absent (an attendance sign-on). |
| `person` | string | yes | Actor text of the person who signed on (the actor of the command). |
| `record_id` | string | yes | The permit. |
| `shift` | string | yes | The start of the shift signed on to (UTC). |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "feed_policy": "none",
      "person": "user:rob",
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2",
      "shift": "2026-12-01T06:00:00Z"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Permit.SignedOn/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Permit.SignedOn.v1"
}
```

## Permit.Suspended

An active permit was suspended (stop work). Stream type `permits.Permit`.

- CloudEvents type: `tl.core.Permit.Suspended.v1`
- Ledger payload class: `PermitSuspendedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `at` | string or null | no | When it happened in the field; absent means the recorded time (D19). |
| `feed_policy` | string | yes | Always `none`: permits make no feed card here. |
| `gas_test_id` | string or null | no | The failing gas test that caused it, or null. |
| `reason` | string | yes | Why it was suspended. |
| `record_id` | string | yes | The permit. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "feed_policy": "none",
      "gas_test_id": null,
      "reason": "Gas alarm",
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Permit.Suspended/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Permit.Suspended.v1"
}
```

## ProcessingJob.Cancelled

A queued job was cancelled before a worker took it.

- CloudEvents type: `tl.core.ProcessingJob.Cancelled.v1`
- Ledger payload class: `ProcessingJobCancelledPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `reason` | string | yes | Why. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "reason": "Wrong file"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/ProcessingJob.Cancelled/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.ProcessingJob.Cancelled.v1"
}
```

## ProcessingJob.Defined

A processing job was queued.

- CloudEvents type: `tl.core.ProcessingJob.Defined.v1`
- Ledger payload class: `ProcessingJobDefinedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `derived_id` | string | yes | Record id of the derived document. |
| `derived_key` | string | yes | Its key. |
| `extractor` | string or null | no | The extractor asked for, or null. |
| `kind` | string | yes | extract or validate. |
| `max_attempts` | integer | yes | Claims allowed. |
| `options` | any | no | Extractor options. |
| `requested_by` | string | yes | The actor who asked. |
| `schema_id` | string | yes | Record id of the schema version. |
| `source_file_id` | string or null | no | The file to read. |
| `source_ref` | string | yes | The provenance string. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "derived_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PD",
      "derived_key": "ISD-001@A/instrument-index",
      "extractor": null,
      "kind": "extract",
      "max_attempts": 3,
      "options": {},
      "requested_by": "user:demo",
      "schema_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P7",
      "source_file_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
      "source_ref": "src.doc.ISD-001@A"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/ProcessingJob.Defined/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.ProcessingJob.Defined.v1"
}
```

## ProcessingJob.Failed

The claimed attempt failed. When `final` is false the job is queued again at `retry_at`.

- CloudEvents type: `tl.core.ProcessingJob.Failed.v1`
- Ledger payload class: `ProcessingJobFailedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `attempt` | integer | yes | The attempt that failed. |
| `error_code` | string | yes | Short code. |
| `error_message` | string | yes | What went wrong, in words, without paths or stack traces. |
| `final` | boolean | yes | True when no attempt is left. |
| `retry_at` | string or null | no | ISO-8601 UTC of the next attempt when not final. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "attempt": 1,
      "error_code": "source_not_available",
      "error_message": "the file is still in quarantine",
      "final": false,
      "retry_at": "2026-10-17T10:01:00.000000Z"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/ProcessingJob.Failed/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.ProcessingJob.Failed.v1"
}
```

## ProcessingJob.Started

A worker claimed a job (attempt n).

- CloudEvents type: `tl.core.ProcessingJob.Started.v1`
- Ledger payload class: `ProcessingJobStartedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `attempt` | integer | yes | The claim number, from 1. |
| `lease_until` | string | yes | ISO-8601 UTC at which the claim expires. |
| `worker` | string | yes | The worker that holds the claim. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "attempt": 1,
      "lease_until": "2026-10-17T10:05:00.000000Z",
      "worker": "worker-1"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/ProcessingJob.Started/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.ProcessingJob.Started.v1"
}
```

## ProcessingJob.Succeeded

The claimed attempt finished and its results were recorded.

- CloudEvents type: `tl.core.ProcessingJob.Succeeded.v1`
- Ledger payload class: `ProcessingJobSucceededPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `attempt` | integer | yes | The attempt that finished. |
| `result` | any | no | A small summary: extraction status, rows, content revision, validation status. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "attempt": 1,
      "result": {
        "content_rev": 1,
        "extraction_status": "ok",
        "rows": 40,
        "validation_status": "valid"
      }
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/ProcessingJob.Succeeded/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.ProcessingJob.Succeeded.v1"
}
```

## ProjectItem.Defined

A library item was adopted into a project. Stream type `materials.ProjectItem`.

- CloudEvents type: `tl.core.ProjectItem.Defined.v1`
- Ledger payload class: `ProjectItemDefinedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `category` | string | yes | Item category, copied. |
| `code` | string | yes | Item code, copied from the library item. |
| `consumable` | boolean | yes | Consumable flag, copied. |
| `item_master_id` | string | yes | Record id of the library item. |
| `uom` | string | yes | Unit of measure, copied (`StockUom`). |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "category": "valve",
      "code": "VLV-GATE-6-150",
      "consumable": false,
      "item_master_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P1",
      "uom": "EA"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/ProjectItem.Defined/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.ProjectItem.Defined.v1"
}
```

## Proposal.Accepted

A person accepted a proposal and its command ran in the same transaction.

- CloudEvents type: `tl.core.Proposal.Accepted.v1`
- Ledger payload class: `ProposalAcceptedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `by` | string | yes | The accepting person, `user:<id>`. |
| `proposal_id` | string | yes |  |
| `result_stream_id` | string | yes | Stream the command wrote to (the new record, the changed record, the link). |
| `result_version` | integer | yes | Stream version after the command. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "by": "user:mlee",
      "proposal_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "result_stream_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P6",
      "result_version": 1
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Proposal.Accepted/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Proposal.Accepted.v1"
}
```

## Proposal.Created

An agent proposed a change. `command` is the command model as the agent built it, with `actor` set to the agent and `source` to `mcp:<agent>`; accepting re-runs it as the accepting person.

- CloudEvents type: `tl.core.Proposal.Created.v1`
- Ledger payload class: `ProposalCreatedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `agent` | string | yes | The proposing actor, `agent:<id>`. |
| `command` | any | yes |  |
| `command_type` | string | yes | Name of the command model (`CreateRecord`, `SetPsetValues`, `AddLink`, `TransitionWorkflow`). |
| `proposal_id` | string | yes |  |
| `summary` | string | yes | One line for the review queue. |
| `tool` | string | yes | The MCP tool that was called (`create_record`, `update_psets`, `link_records`, `transition_workflow`). |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "agent": "agent:triage",
      "command": {
        "actor": "agent:triage",
        "numbering": {},
        "psets": {},
        "record_type": "core.Record",
        "scope": "project:P123",
        "source": "mcp:triage",
        "title": "Weld NCR"
      },
      "command_type": "CreateRecord",
      "proposal_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "summary": "Create record: Weld NCR",
      "tool": "create_record"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Proposal.Created/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Proposal.Created.v1"
}
```

## Proposal.Failed

A person accepted a proposal, but the command was refused (the record changed since, a guard failed). The command's own writes were rolled back; this event is written in a fresh transaction.

- CloudEvents type: `tl.core.Proposal.Failed.v1`
- Ledger payload class: `ProposalFailedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `by` | string | yes |  |
| `error` | string | yes | `<ErrorClass>: <message>` of the refusal. |
| `proposal_id` | string | yes |  |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "by": "user:mlee",
      "error": "ConcurrencyError: expected version 3, stream is at 4",
      "proposal_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P5"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Proposal.Failed/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Proposal.Failed.v1"
}
```

## Proposal.Rejected

A person rejected a proposal. Nothing else was written.

- CloudEvents type: `tl.core.Proposal.Rejected.v1`
- Ledger payload class: `ProposalRejectedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `by` | string | yes |  |
| `proposal_id` | string | yes |  |
| `reason` | string | yes | Why, for the agent and the audit trail. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "by": "user:mlee",
      "proposal_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "reason": "Duplicate of NCR-0042"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Proposal.Rejected/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Proposal.Rejected.v1"
}
```

## Pset.ValuesSet

Values of a property set were written on a record.

- CloudEvents type: `tl.core.Pset.ValuesSet.v1`
- Ledger payload class: `PsetValuesSetPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `conformance` | string or null | no | Conformance after the write: ok, warning, nonconformant or waived. |
| `effective_schema_hash` | string or null | no | Hash of the effective schema in force. |
| `layer` | string | yes | Pset layer: standard, custom or project. |
| `pset` | string | yes | Property-set name. |
| `units` | any | no | Units of the written properties, when the schema declares them. |
| `values` | any | yes |  |

### Sample delivered event

```json
{
  "data": {
    "changes": {
      "psets.valve_data.size_in": [
        null,
        4
      ]
    },
    "detail": {
      "conformance": "ok",
      "effective_schema_hash": "9f2c",
      "layer": "standard",
      "pset": "valve_data",
      "units": {
        "size_in": "in"
      },
      "values": {
        "size_in": 4
      }
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Pset.ValuesSet/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Pset.ValuesSet.v1"
}
```

## PunchItem.Cleared

A punch item was cleared by its assignee. Stream type `quality.PunchItem`.

- CloudEvents type: `tl.core.PunchItem.Cleared.v1`
- Ledger payload class: `PunchItemClearedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `at` | string | yes | When it was cleared. |
| `by` | string | yes | Actor text of who cleared it. |
| `feed_policy` | string | yes | Always `none`: a punch item makes no feed card. |
| `note` | string | yes | What was done. |
| `record_id` | string | yes | The punch item. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "at": "2026-12-02T09:30:00Z",
      "by": "user:rob",
      "feed_policy": "none",
      "note": "Guard fitted",
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/PunchItem.Cleared/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.PunchItem.Cleared.v1"
}
```

## PunchItem.Edited

A punch item was edited; only the fields that changed are present. Stream type `quality.PunchItem`.

- CloudEvents type: `tl.core.PunchItem.Edited.v1`
- Ledger payload class: `PunchItemEditedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `at` | string or null | no | When it happened in the field; absent means the recorded time (D19). |
| `changes` | any | yes |  |
| `feed_policy` | string | yes | Always `none`: a punch item makes no feed card. |
| `record_id` | string | yes | The punch item. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "changes": {
        "area": [
          "A1",
          "A2"
        ]
      },
      "feed_policy": "none",
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/PunchItem.Edited/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.PunchItem.Edited.v1"
}
```

## PunchItem.Raised

A punch item was raised. Stream type `quality.PunchItem`.

- CloudEvents type: `tl.core.PunchItem.Raised.v1`
- Ledger payload class: `PunchItemRaisedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `area` | string or null | no | Area, or null. |
| `assignee` | string or null | no | Assignee, or null. |
| `at` | string or null | no | When it happened in the field; absent means the recorded time (D19). |
| `category` | string | yes | A, B or C. |
| `due_on` | string or null | no | YYYY-MM-DD, or null. |
| `feed_policy` | string | yes | Always `none`: a punch item makes no feed card. |
| `raised_by` | string | yes | Actor text of who raised it. |
| `record_id` | string | yes | The punch item. |
| `source_id` | string or null | no | The record it was raised from, or null. |
| `system` | string or null | no | System, or null. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "area": "A1",
      "assignee": "user:rob",
      "category": "B",
      "due_on": "2026-12-01",
      "feed_policy": "none",
      "raised_by": "user:uma",
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2",
      "source_id": null,
      "system": "47-01"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/PunchItem.Raised/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.PunchItem.Raised.v1"
}
```

## PunchItem.Reopened

A cleared or verified punch item was reopened by a controller. Stream type `quality.PunchItem`.

- CloudEvents type: `tl.core.PunchItem.Reopened.v1`
- Ledger payload class: `PunchItemReopenedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `at` | string or null | no | When it happened in the field; absent means the recorded time (D19). |
| `by` | string | yes | Actor text of who reopened it. |
| `feed_policy` | string | yes | Always `none`: a punch item makes no feed card. |
| `reason` | string | yes | Why it was reopened. |
| `record_id` | string | yes | The punch item. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "by": "user:sue",
      "feed_policy": "none",
      "reason": "Guard loose",
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/PunchItem.Reopened/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.PunchItem.Reopened.v1"
}
```

## PunchItem.Verified

A cleared punch item was verified by a controller. Stream type `quality.PunchItem`.

- CloudEvents type: `tl.core.PunchItem.Verified.v1`
- Ledger payload class: `PunchItemVerifiedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `at` | string | yes | When it was verified. |
| `by` | string | yes | Actor text of who verified it. |
| `feed_policy` | string | yes | Always `none`: a punch item makes no feed card. |
| `record_id` | string | yes | The punch item. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "at": "2026-12-03T14:00:00Z",
      "by": "user:sue",
      "feed_policy": "none",
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/PunchItem.Verified/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.PunchItem.Verified.v1"
}
```

## PunchItem.Voided

An open or cleared punch item was voided by a controller. Stream type `quality.PunchItem`.

- CloudEvents type: `tl.core.PunchItem.Voided.v1`
- Ledger payload class: `PunchItemVoidedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `at` | string or null | no | When it happened in the field; absent means the recorded time (D19). |
| `by` | string | yes | Actor text of who voided it. |
| `feed_policy` | string | yes | Always `none`: a punch item makes no feed card. |
| `reason` | string | yes | Why it was voided. |
| `record_id` | string | yes | The punch item. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "by": "user:sue",
      "feed_policy": "none",
      "reason": "Raised twice",
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/PunchItem.Voided/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.PunchItem.Voided.v1"
}
```

## Receipt.Accepted

The receipt was accepted; one stock lot exists per line. Delivered to webhook subscribers. Stream type `materials.Receipt`.

- CloudEvents type: `tl.core.Receipt.Accepted.v1`
- Ledger payload class: `ReceiptAcceptedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `decided_by` | string | yes | Actor who accepted the receipt. |
| `decided_on` | string | yes | ISO date of the decision. |
| `lots` | any | yes |  |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "decided_by": "user:jsmith",
      "decided_on": "2026-11-02",
      "lots": [
        {
          "line": 1,
          "lot_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P5"
        }
      ]
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Receipt.Accepted/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Receipt.Accepted.v1"
}
```

## Receipt.Defined

A delivery was received (state Received). Stream type `materials.Receipt`.

- CloudEvents type: `tl.core.Receipt.Defined.v1`
- Ledger payload class: `ReceiptDefinedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `delivery_ref` | string or null | no | Delivery note reference, at most 60 characters; null when none. |
| `lines` | any | yes |  |
| `location_id` | string | yes | Record id of the location the delivery is received into. |
| `po_line_id` | string or null | no | Record id of the PO line received against; null when none. |
| `received_on` | string | yes | ISO date the delivery arrived. |
| `supplier_text` | string | yes | Supplier name as the delivery note words it, at most 120 characters. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "delivery_ref": "DN-8841",
      "lines": [
        {
          "condition": "good",
          "heat_no": "H12345",
          "line_no": 1,
          "project_item_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P3",
          "qty": "12.000",
          "serials_text": null,
          "uom": "EA"
        }
      ],
      "location_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2",
      "po_line_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P4",
      "received_on": "2026-11-02",
      "supplier_text": "Acme Valves"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Receipt.Defined/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Receipt.Defined.v1"
}
```

## Receipt.Inspected

The delivery was inspected (Received to Inspected). Stream type `materials.Receipt`.

- CloudEvents type: `tl.core.Receipt.Inspected.v1`
- Ledger payload class: `ReceiptInspectedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `inspected_by` | string | yes | Actor who inspected the delivery. |
| `inspected_on` | string | yes | ISO date of the inspection. |
| `notes` | string or null | no | Inspector's notes; null when none. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "inspected_by": "user:jsmith",
      "inspected_on": "2026-11-02",
      "notes": null
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Receipt.Inspected/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Receipt.Inspected.v1"
}
```

## Receipt.Rejected

The receipt was rejected; no stock was made. Delivered to webhook subscribers. Stream type `materials.Receipt`.

- CloudEvents type: `tl.core.Receipt.Rejected.v1`
- Ledger payload class: `ReceiptRejectedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `decided_by` | string | yes | Actor who rejected the receipt. |
| `decided_on` | string | yes | ISO date of the decision. |
| `reason` | string | yes | Why the delivery was rejected. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "decided_by": "user:jsmith",
      "decided_on": "2026-11-02",
      "reason": "Wrong heat on the MTR"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Receipt.Rejected/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Receipt.Rejected.v1"
}
```

## Receipt.Revised

A receipt was corrected while it was still Received; only the fields that changed are present. Stream type `materials.Receipt`.

- CloudEvents type: `tl.core.Receipt.Revised.v1`
- Ledger payload class: `ReceiptRevisedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `delivery_ref` | string or null | no | Delivery note reference, at most 60 characters; null when none. |
| `lines` | any | no | List of lines, at most 50: {line_no, project_item_id, qty (decimal text), uom, heat_no, condition, serials_text}. |
| `location_id` | string or null | no | Record id of the location the delivery is received into. |
| `po_line_id` | string or null | no | Record id of the PO line received against; null when none. |
| `received_on` | string or null | no | ISO date the delivery arrived. |
| `supplier_text` | string or null | no | Supplier name as the delivery note words it, at most 120 characters. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "delivery_ref": "DN-8842"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Receipt.Revised/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Receipt.Revised.v1"
}
```

## Record.BodyStored

The body of an object-backed record was stored as a content-addressed object. The body itself is never in the ledger. A new body is a new object (a new hash); the old one stays, and `previous_hash` chains the versions.

- CloudEvents type: `tl.core.Record.BodyStored.v1`
- Ledger payload class: `RecordBodyStoredPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `pointer` | any | yes |  |
| `previous_hash` | string or null | no | Hash of the body this one replaces; null for the first body. |
| `stream_id` | string | yes | The record (this stream). |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "pointer": {
        "hash": "9c1f0e3a5b7d2c4f6a8b0d1e3f5a7c9b2d4f6a8c0e1b3d5f7a9c2e4b6d8f0a1c",
        "schema_hash": "7a3b1c0d9e8f7a6b5c4d3e2f1a0b9c8d7e6f5a4b3c2d1e0f9a8b7c6d5e4f3a2b",
        "size": 412,
        "uri": "records/co.acme.LiftPlan/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5/9c1f0e3a5b7d2c4f6a8b0d1e3f5a7c9b2d4f6a8c0e1b3d5f7a9c2e4b6d8f0a1c.json"
      },
      "previous_hash": null,
      "stream_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P5"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Record.BodyStored/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Record.BodyStored.v1"
}
```

## Record.Corrected

A recorded value was corrected after the fact; history keeps the original.

- CloudEvents type: `tl.core.Record.Corrected.v1`
- Ledger payload class: `RecordCorrectedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `changes` | any | yes |  |
| `reason` | string | yes | Why it was corrected. |

### Sample delivered event

```json
{
  "data": {
    "changes": {
      "title": [
        "Gate vlave",
        "Gate valve"
      ]
    },
    "detail": {
      "changes": {
        "title": [
          "Gate vlave",
          "Gate valve"
        ]
      },
      "reason": "Typo"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Record.Corrected/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Record.Corrected.v1"
}
```

## Record.Created

A record was created.

- CloudEvents type: `tl.core.Record.Created.v1`
- Ledger payload class: `RecordCreatedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `description` | string or null | no | Description. |
| `key` | string or null | no | Human-readable key; null until numbering assigns one. |
| `psets` | any | no | Initial property-set values keyed by pset name. |
| `record_type` | string | yes | Fully qualified record type. |
| `title` | string | yes | Title. |

### Sample delivered event

```json
{
  "data": {
    "changes": {
      "key": [
        null,
        "P123-REC-0001"
      ],
      "title": [
        null,
        "Gate valve 47-1234"
      ]
    },
    "detail": {
      "description": null,
      "key": "P123-REC-0001",
      "psets": {},
      "record_type": "core.Record",
      "title": "Gate valve 47-1234"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Record.Created/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Record.Created.v1"
}
```

## Record.Updated

One or more fields of a record changed.

- CloudEvents type: `tl.core.Record.Updated.v1`
- Ledger payload class: `RecordUpdatedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `changes` | any | yes |  |

### Sample delivered event

```json
{
  "data": {
    "changes": {
      "title": [
        "Gate valve",
        "Gate valve 47-1234"
      ]
    },
    "detail": {
      "changes": {
        "title": [
          "Gate valve",
          "Gate valve 47-1234"
        ]
      }
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Record.Updated/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Record.Updated.v1"
}
```

## Record.Voided

A record was voided. The record stays in the ledger.

- CloudEvents type: `tl.core.Record.Voided.v1`
- Ledger payload class: `RecordVoidedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `reason` | string | yes | Why it was voided. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "reason": "Entered in error"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Record.Voided/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Record.Voided.v1"
}
```

## Rendition.Defined

A file was registered as a rendition of a revision.

- CloudEvents type: `tl.core.Rendition.Defined.v1`
- Ledger payload class: `RenditionDefinedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `content_type` | string | yes | Media type. |
| `document_id` | string | yes | Record id of the document. |
| `file_id` | string | yes | File id in the file service. |
| `filename` | string | yes | File name. |
| `kind` | string | yes | native, pdf, markup or signed. |
| `page_count` | integer or null | no | Number of pages, when known. |
| `replace_reason` | string or null | no | The admin's reason when a signed copy was registered or replaced; null for every other rendition. |
| `revision_id` | string | yes | Record id of the revision. |
| `sha256` | string | yes | Hex SHA-256 of the bytes. |
| `size` | integer | yes | Size in bytes. |
| `supersedes` | any | no | Record ids of the renditions of the same kind this one replaces. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "content_type": "application/pdf",
      "document_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "file_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P7",
      "filename": "ISO-1234-A.pdf",
      "kind": "pdf",
      "page_count": 3,
      "revision_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P6",
      "sha256": "9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08",
      "size": 48213,
      "supersedes": []
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Rendition.Defined/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Rendition.Defined.v1"
}
```

## Rendition.Superseded

A rendition was replaced by a newer one of the same kind on the same revision.

- CloudEvents type: `tl.core.Rendition.Superseded.v1`
- Ledger payload class: `RenditionSupersededPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `superseded_by` | string | yes | Record id of the newer rendition. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "superseded_by": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P6"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Rendition.Superseded/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Rendition.Superseded.v1"
}
```

## Requisition.Approved

A requisition was approved and its work order opened. Stream type `requisitions.<kind>` (the requisition's own stream).

- CloudEvents type: `tl.core.Requisition.Approved.v1`
- Ledger payload class: `RequisitionApprovedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `approved_by` | string | yes | Actor text of the approver. |
| `at` | string or null | no | UTC time the fact happened; null means the time it was recorded (valid time, ADR-0026). |
| `feed_policy` | string or null | no | The feed policy the handler fixed when it wrote the event; always "full". |
| `feed_text` | string or null | no | The line of the feed card. |
| `work_order_id` | string | yes | The work order opened. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "approved_by": "user:sam",
      "at": "2026-11-02T08:00:00Z",
      "feed_policy": "full",
      "feed_text": "Requisition P123-REQ-LAB-0001 approved",
      "work_order_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Requisition.Approved/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Requisition.Approved.v1"
}
```

## Requisition.Cancelled

A requisition was cancelled by its requester or an approver. Stream type `requisitions.<kind>` (the requisition's own stream).

- CloudEvents type: `tl.core.Requisition.Cancelled.v1`
- Ledger payload class: `RequisitionCancelledPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `at` | string or null | no | UTC time the fact happened; null means the time it was recorded (valid time, ADR-0026). |
| `by` | string | yes | Actor text of who cancelled. |
| `reason` | string | yes | Why. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "at": "2026-11-02T08:00:00Z",
      "by": "user:ana",
      "reason": "Plans changed"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Requisition.Cancelled/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Requisition.Cancelled.v1"
}
```

## Requisition.Fulfilled

Stock was issued against a material requisition, in part or in full. Stream type `requisitions.<kind>` (the requisition's own stream).

- CloudEvents type: `tl.core.Requisition.Fulfilled.v1`
- Ledger payload class: `RequisitionFulfilledPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `at` | string or null | no | UTC time the fact happened; null means the time it was recorded (valid time, ADR-0026). |
| `feed_policy` | string or null | no | The feed policy the handler fixed when it wrote the event; always "none" (no feed card). |
| `lines` | any | yes |  |
| `short_lines` | integer or null | no | How many lines of the requisition are still short. |
| `shortage_qty` | string or null | no | Never written. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "at": "2026-11-02T08:00:00Z",
      "feed_policy": "none",
      "lines": [
        {
          "fulfilled_qty": "6.000",
          "issued_qty": "6.000",
          "item_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P1",
          "line": 1,
          "picks": [
            {
              "location_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2",
              "lot_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P3",
              "movement_event_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P4",
              "qty": "6.000"
            }
          ],
          "short_qty": "2.000",
          "uom": "EA"
        }
      ],
      "short_lines": 1
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Requisition.Fulfilled/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Requisition.Fulfilled.v1"
}
```

## Requisition.Raised

A requisition was raised. The fields are the base fields of every kind and the fields of the kind named by `kind`; the other kinds' fields are absent. Stream type `requisitions.<kind>` (the requisition's own stream).

- CloudEvents type: `tl.core.Requisition.Raised.v1`
- Ledger payload class: `RequisitionRaisedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `at` | string or null | no | UTC time the fact happened; null means the time it was recorded (valid time, ADR-0026). |
| `classification` | string or null | no | Labour: the classification, or null. |
| `craft` | string or null | no | Labour: the craft. |
| `duration_days` | integer or null | no | Scaffold: 1 to 1000. |
| `elevation` | string or null | no | Scaffold: elevation, or null. |
| `end_date` | string or null | no | Labour: YYYY-MM-DD. |
| `for_record_id` | string or null | no | The IWP or CWP the request serves, or null. |
| `from_location_id` | string or null | no | Material: the location to issue from, or null. |
| `general_type` | string or null | no | General: code of the code list GeneralRequisitionType. |
| `gridline` | string or null | no | Scaffold: gridline, or null. |
| `headcount` | integer or null | no | Labour: people wanted, 1 to 500. |
| `height_m` | string or null | no | Scaffold: decimal text, or null. |
| `kind` | string | yes | labor, material, general or scaffold. |
| `length_m` | string or null | no | Scaffold: decimal text, or null. |
| `lines` | any | no | Material: list of lines {item_id, qty, uom, cost_code_id, fulfilled_qty}; quantities are decimal text. |
| `load_class` | string or null | no | Scaffold: load class, or null. |
| `location_text` | string or null | no | Where, in words, or null. |
| `need_by` | string or null | no | YYYY-MM-DD, or null. |
| `priority` | string | yes | low, normal, high or urgent. |
| `purpose` | string or null | no | Scaffold: what it is for. |
| `requester` | string | yes | Actor text of the requester. |
| `requirements` | string or null | no | Labour: special requirements, or null. |
| `shift` | string or null | no | Labour: the shift, or null. |
| `start_date` | string or null | no | Labour: YYYY-MM-DD. |
| `subject` | string | yes | What is asked for. |
| `width_m` | string or null | no | Scaffold: decimal text, or null. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "at": "2026-11-02T08:00:00Z",
      "craft": "Pipefitter",
      "end_date": "2026-11-13",
      "headcount": 6,
      "kind": "labor",
      "priority": "normal",
      "requester": "user:ana",
      "start_date": "2026-11-02",
      "subject": "Six pipefitters for tie-ins"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Requisition.Raised/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Requisition.Raised.v1"
}
```

## Requisition.Rejected

A requisition was rejected with a reason. Stream type `requisitions.<kind>` (the requisition's own stream).

- CloudEvents type: `tl.core.Requisition.Rejected.v1`
- Ledger payload class: `RequisitionRejectedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `at` | string or null | no | UTC time the fact happened; null means the time it was recorded (valid time, ADR-0026). |
| `by` | string | yes | Actor text of the approver. |
| `feed_policy` | string or null | no | The feed policy the handler fixed when it wrote the event; always "full". |
| `feed_text` | string or null | no | The line of the feed card. |
| `reason` | string | yes | Why, at most 300 characters. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "at": "2026-11-02T08:00:00Z",
      "by": "user:sam",
      "feed_policy": "full",
      "feed_text": "Requisition P123-REQ-LAB-0001 rejected",
      "reason": "Crew not needed"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Requisition.Rejected/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Requisition.Rejected.v1"
}
```

## Requisition.Revised

Fields of a requisition changed while it was Requested. Stream type `requisitions.<kind>` (the requisition's own stream).

- CloudEvents type: `tl.core.Requisition.Revised.v1`
- Ledger payload class: `RequisitionRevisedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `at` | string or null | no | UTC time the fact happened; null means the time it was recorded (valid time, ADR-0026). |
| `changes` | any | yes |  |
| `feed_policy` | string or null | no | The feed policy the handler fixed when it wrote the event; always "none" (no feed card). |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "at": "2026-11-02T08:00:00Z",
      "changes": {
        "need_by": [
          null,
          "2026-11-09"
        ]
      },
      "feed_policy": "none"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Requisition.Revised/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Requisition.Revised.v1"
}
```

## ResponseClock.Cancelled

The clock was cancelled: no answer is needed any more.

- CloudEvents type: `tl.core.ResponseClock.Cancelled.v1`
- Ledger payload class: `ResponseClockCancelledPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `day` | string | yes | ISO date. |
| `reason` | string | yes | Why. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "day": "2026-10-25",
      "reason": "Withdrawn by the client"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/ResponseClock.Cancelled/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.ResponseClock.Cancelled.v1"
}
```

## ResponseClock.Expired

The sweep found a running clock past its due date. A late answer still ends it with `ResponseClock.Met`.

- CloudEvents type: `tl.core.ResponseClock.Expired.v1`
- Ledger payload class: `ResponseClockExpiredPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `day` | string | yes | ISO date of the sweep. |
| `days_overdue` | integer | yes | Days past the due date on the clock's own count. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "day": "2026-11-01",
      "days_overdue": 1
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/ResponseClock.Expired/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.ResponseClock.Expired.v1"
}
```

## ResponseClock.Met

The clock was met: the answer came in time (or late; the date says which).

- CloudEvents type: `tl.core.ResponseClock.Met.v1`
- Ledger payload class: `ResponseClockMetPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `day` | string | yes | ISO date of the answer. |
| `reason` | string or null | no | How it was met. |
| `response_id` | string or null | no | Record id of the answering item, when there is one. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "day": "2026-10-25",
      "reason": null,
      "response_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P5"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/ResponseClock.Met/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.ResponseClock.Met.v1"
}
```

## ResponseClock.Paused

A clock was paused; the days of the pause do not count.

- CloudEvents type: `tl.core.ResponseClock.Paused.v1`
- Ledger payload class: `ResponseClockPausedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `day` | string | yes | ISO date of the pause. |
| `reason` | string | yes | Why. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "day": "2026-10-20",
      "reason": "Waiting for the client to send the drawing"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/ResponseClock.Paused/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.ResponseClock.Paused.v1"
}
```

## ResponseClock.Restarted

A clock started its count again from a new day zero, with the same parameters.

- CloudEvents type: `tl.core.ResponseClock.Restarted.v1`
- Ledger payload class: `ResponseClockRestartedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `due_on` | string | yes | The new due date. |
| `reason` | string | yes | Why. |
| `start_on` | string | yes | ISO date of the new day zero. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "due_on": "2026-11-10",
      "reason": "A revised letter was issued",
      "start_on": "2026-10-27"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/ResponseClock.Restarted/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.ResponseClock.Restarted.v1"
}
```

## ResponseClock.Resumed

A paused clock ran again; the due date moved by the days of the pause.

- CloudEvents type: `tl.core.ResponseClock.Resumed.v1`
- Ledger payload class: `ResponseClockResumedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `day` | string | yes | ISO date of the resume. |
| `due_on` | string | yes | The new due date. |
| `reason` | string or null | no | Why, when the date is before today. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "day": "2026-10-23",
      "due_on": "2026-11-03",
      "reason": null
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/ResponseClock.Resumed/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.ResponseClock.Resumed.v1"
}
```

## ResponseClock.Started

A response clock started. The first event of a clock; it carries every parameter of the count and the due date the engine computed from them and the named calendar version.

- CloudEvents type: `tl.core.ResponseClock.Started.v1`
- Ledger payload class: `ResponseClockStartedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `calendar` | string | yes | Calendar and version, code@version. |
| `clause_id` | string or null | no | Record id of the contract clause. |
| `day_type` | string | yes | calendar or working. |
| `due_on` | string | yes | ISO date the clock expires. |
| `duration_days` | integer | yes | Length in days of the unit. |
| `item_id` | string | yes | Record id of the item. |
| `item_number` | string | yes | Its number. |
| `kind` | string | yes | response_from_them, response_from_us or time_bar. |
| `label` | string | yes | What the clock waits for. |
| `owner` | string or null | no | The actor responsible. |
| `start_on` | string | yes | ISO date of day zero. |
| `trigger` | string | yes | What started it: receipt, issue, triage, awareness (a time bar counted from the day the contractor became aware) or manual. |
| `warn_days` | any | yes |  |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "calendar": "P123-default@1",
      "clause_id": null,
      "day_type": "calendar",
      "due_on": "2026-10-31",
      "duration_days": 14,
      "item_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "item_number": "P123-COR-0002",
      "kind": "response_from_them",
      "label": "Reply expected",
      "owner": "user:amy",
      "start_on": "2026-10-17",
      "trigger": "issue",
      "warn_days": [
        7,
        3,
        1
      ]
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/ResponseClock.Started/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.ResponseClock.Started.v1"
}
```

## ResponseClock.Warned

The sweep found a running clock at or inside a warning threshold smaller than the last one raised. The smallest crossed threshold is recorded.

- CloudEvents type: `tl.core.ResponseClock.Warned.v1`
- Ledger payload class: `ResponseClockWarnedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `day` | string | yes | ISO date of the sweep. |
| `days_left` | integer | yes | Days left on the clock's own count when the sweep ran. |
| `level` | integer | yes | The threshold in days that was crossed. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "day": "2026-10-28",
      "days_left": 3,
      "level": 3
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/ResponseClock.Warned/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.ResponseClock.Warned.v1"
}
```

## ReviewCycle.Closed

A review cycle was closed with an overall outcome.

- CloudEvents type: `tl.core.ReviewCycle.Closed.v1`
- Ledger payload class: `ReviewCycleClosedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `closed_on` | string | yes | ISO date it was closed. |
| `outcome` | string | yes | approved, approved_with_comments or rejected; withdrawn when nobody answered. |
| `reason` | string or null | no | Why it was closed, when not every reviewer answered or the outcome was stated. |
| `worst_answer` | string or null | no | The worst recorded answer when an admin closed with a milder outcome; null otherwise. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "closed_on": "2026-10-16",
      "outcome": "approved_with_comments",
      "reason": null,
      "worst_answer": null
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/ReviewCycle.Closed/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.ReviewCycle.Closed.v1"
}
```

## ReviewCycle.Defined

A review of a revision was opened with its reviewers.

- CloudEvents type: `tl.core.ReviewCycle.Defined.v1`
- Ledger payload class: `ReviewCycleDefinedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `document_id` | string | yes | Record id of the document. |
| `due_date` | string or null | no | ISO date by which every reviewer should answer. |
| `opened_on` | string | yes | ISO date the cycle was opened. |
| `reviewers` | any | yes |  |
| `revision_id` | string | yes | Record id of the revision under review. |
| `round` | integer | yes | Review round of the revision, from 1. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "document_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "due_date": "2026-10-20",
      "opened_on": "2026-10-13",
      "reviewers": [
        {
          "due_date": null,
          "reviewer": "user:ana"
        }
      ],
      "revision_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P6",
      "round": 1
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/ReviewCycle.Defined/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.ReviewCycle.Defined.v1"
}
```

## ReviewCycle.OutcomeRecorded

A reviewer answered.

- CloudEvents type: `tl.core.ReviewCycle.OutcomeRecorded.v1`
- Ledger payload class: `ReviewCycleOutcomeRecordedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `comment` | string or null | no | The reviewer's comment. |
| `outcome` | string | yes | approved, approved_with_comments or rejected. |
| `recorded_by` | string or null | no | The actor who recorded the answer when it was not the reviewer (admin); null otherwise. |
| `responded_on` | string | yes | ISO date of the answer. |
| `reviewer` | string | yes | The reviewer who answered. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "comment": "Check the weld map",
      "outcome": "approved_with_comments",
      "recorded_by": null,
      "responded_on": "2026-10-15",
      "reviewer": "user:ana"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/ReviewCycle.OutcomeRecorded/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.ReviewCycle.OutcomeRecorded.v1"
}
```

## Revision.Defined

A revision of a document was created, as a draft.

- CloudEvents type: `tl.core.Revision.Defined.v1`
- Ledger payload class: `RevisionDefinedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `change_note` | string or null | no | What changed since the previous revision. |
| `code` | string | yes | The revision code. |
| `document_id` | string | yes | Record id of the document. |
| `document_number` | string | yes | The document number. |
| `intended_status` | string or null | no | The issue status it is meant to be issued with. |
| `ordinal` | integer | yes | Position among the document's revisions, from 1. |
| `previous_revision_id` | string or null | no | Record id of the previous revision. |
| `purpose` | string or null | no | Purpose or issue reason. |
| `revision_date` | string or null | no | ISO date of the revision. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "change_note": null,
      "code": "A",
      "document_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "document_number": "ISO-1234",
      "intended_status": "IFR",
      "ordinal": 1,
      "previous_revision_id": null,
      "purpose": "First issue for review",
      "revision_date": "2026-10-13"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Revision.Defined/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Revision.Defined.v1"
}
```

## Revision.Issued

A revision was issued with an issue status; it is now current for its status class.

- CloudEvents type: `tl.core.Revision.Issued.v1`
- Ledger payload class: `RevisionIssuedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `date_reason` | string or null | no | Why the date is before the day it was recorded; null when it is that day. |
| `issue_status` | string | yes | The issue status (IFR, IFC, AFC, ASB). |
| `issued_on` | string | yes | ISO date of the issue. |
| `status_class` | string | yes | Its status class (review, construction, record). |
| `superseded_revision_ids` | any | no | Record ids of the revisions that stopped being current because of this issue. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "issue_status": "IFC",
      "issued_on": "2026-10-13",
      "status_class": "construction",
      "superseded_revision_ids": []
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Revision.Issued/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Revision.Issued.v1"
}
```

## Revision.Superseded

An issued revision stopped being current because a later one replaced it. It stays visible as superseded.

- CloudEvents type: `tl.core.Revision.Superseded.v1`
- Ledger payload class: `RevisionSupersededPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `reason` | string or null | no | Why. |
| `status_class` | string or null | no | The status class it was current in. |
| `superseded_by` | string | yes | Record id of the revision that replaces it. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "reason": "Revision B issued",
      "status_class": "review",
      "superseded_by": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P6"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Revision.Superseded/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Revision.Superseded.v1"
}
```

## Rule.Blocked

A matched event did not run the rule: the step was refused, the causation depth limit or a budget stopped it.

- CloudEvents type: `tl.core.Rule.Blocked.v1`
- Ledger payload class: `RuleBlockedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `depth` | integer | yes | Causation depth of the trigger. |
| `outcome` | string | yes | refused, depth_limit or budget. |
| `problems` | any | yes |  |
| `rule_id` | string | yes | Rule id. |
| `rule_version` | integer | yes | Rule version. |
| `trigger_event_id` | string | yes | The event that matched. |
| `trigger_seq` | integer | yes | Its seq. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "depth": 3,
      "outcome": "depth_limit",
      "problems": [
        {
          "code": "depth_limit",
          "message": "The causation depth limit of 3 was reached."
        }
      ],
      "rule_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P7",
      "rule_version": 2,
      "trigger_event_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P8",
      "trigger_seq": 412
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Rule.Blocked/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Rule.Blocked.v1"
}
```

## Rule.Created

A rule was created. It starts disabled and in propose mode.

- CloudEvents type: `tl.core.Rule.Created.v1`
- Ledger payload class: `RuleCreatedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `access` | string | yes | user or controller. |
| `condition` | string or null | no | Query-language condition on the subject record. |
| `enabled` | boolean or null | no | Whether it runs. |
| `integration_app` | string or null | no | Integration app name. |
| `key` | string | yes | Rule key (slug). |
| `mode` | string | yes | act or propose. |
| `owner` | string | yes | Owner actor. |
| `rule_id` | string | yes | Rule id. |
| `service_actor` | string | yes | svc:rule-<slug>. |
| `then` | any | yes |  |
| `title` | string | yes | Title. |
| `version` | integer | yes | Rule version. |
| `when` | any | yes |  |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "access": "user",
      "condition": null,
      "enabled": false,
      "integration_app": null,
      "key": "hse-notify",
      "mode": "propose",
      "owner": "user:jsmith",
      "rule_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P7",
      "service_actor": "svc:rule-hse-notify",
      "then": [
        {
          "args": {
            "body": "HSE notified of ${subject_key}"
          },
          "command": "PostToFeed"
        }
      ],
      "title": "Notify HSE on #safety",
      "version": 1,
      "when": {
        "event_types": [
          "Feed.PostCreated"
        ],
        "hashtags": [
          "safety"
        ]
      }
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Rule.Created/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Rule.Created.v1"
}
```

## Rule.Disabled

A rule was switched off.

- CloudEvents type: `tl.core.Rule.Disabled.v1`
- Ledger payload class: `RuleDisabledPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `reason` | string or null | no | Why. |
| `rule_id` | string | yes | Rule id. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "reason": "noisy",
      "rule_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P7"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Rule.Disabled/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Rule.Disabled.v1"
}
```

## Rule.Enabled

A rule was switched on, from this event on.

- CloudEvents type: `tl.core.Rule.Enabled.v1`
- Ledger payload class: `RuleEnabledPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `reason` | string or null | no | Why. |
| `rule_id` | string | yes | Rule id. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "reason": "after dry run",
      "rule_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P7"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Rule.Enabled/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Rule.Enabled.v1"
}
```

## Rule.Revised

A rule was revised; the event carries the whole new rule. Switching to act mode is a revision with a reason.

- CloudEvents type: `tl.core.Rule.Revised.v1`
- Ledger payload class: `RuleRevisedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `reason` | string | yes | Why. |
| `rule` | any | yes |  |
| `rule_id` | string | yes | Rule id. |
| `version` | integer | yes | The new rule version. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "reason": "ready to act",
      "rule": {
        "key": "hse-notify",
        "mode": "act",
        "version": 2
      },
      "rule_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P7",
      "version": 2
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Rule.Revised/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Rule.Revised.v1"
}
```

## Scaffold.Designed

The scaffold design was done. Stream type `scaffold.Scaffold`.

- CloudEvents type: `tl.core.Scaffold.Designed.v1`
- Ledger payload class: `ScaffoldDesignedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `at` | string or null | no | When it happened in the field; absent means the recorded time (D19). |
| `feed_policy` | string | yes | Always `none`: a scaffold makes no feed card. |
| `note` | string or null | no | A note, or null. |
| `record_id` | string | yes | The scaffold. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "feed_policy": "none",
      "note": "Drawing SD-12",
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Scaffold.Designed/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Scaffold.Designed.v1"
}
```

## Scaffold.DismantleStarted

Dismantling began. Stream type `scaffold.Scaffold`.

- CloudEvents type: `tl.core.Scaffold.DismantleStarted.v1`
- Ledger payload class: `ScaffoldDismantleStartedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `at` | string or null | no | When it happened in the field; absent means the recorded time (D19). |
| `feed_policy` | string | yes | Always `none`: a scaffold makes no feed card. |
| `reason` | string | yes | Why it is being taken down. |
| `record_id` | string | yes | The scaffold. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "feed_policy": "none",
      "reason": "Work complete",
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Scaffold.DismantleStarted/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Scaffold.DismantleStarted.v1"
}
```

## Scaffold.Erecting

Erection began; the first inspection falls due one interval later. Stream type `scaffold.Scaffold`.

- CloudEvents type: `tl.core.Scaffold.Erecting.v1`
- Ledger payload class: `ScaffoldErectingPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `at` | string or null | no | When it happened in the field; absent means the recorded time (D19). |
| `feed_policy` | string | yes | Always `none`: a scaffold makes no feed card. |
| `next_due_on` | string | yes | YYYY-MM-DD of the first inspection due, from the erect date and the interval setting. |
| `note` | string or null | no | A note, or null. |
| `record_id` | string | yes | The scaffold. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "feed_policy": "none",
      "next_due_on": "2026-11-09",
      "note": null,
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Scaffold.Erecting/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Scaffold.Erecting.v1"
}
```

## Scaffold.Inspected

The scaffold was inspected and tagged; the inspection is the record `inspection_id`. Stream type `scaffold.Scaffold`.

- CloudEvents type: `tl.core.Scaffold.Inspected.v1`
- Ledger payload class: `ScaffoldInspectedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `at` | string or null | no | When the inspection happened in the field; absent means the recorded time (D19). |
| `feed_policy` | string | yes | Always `none`: a scaffold makes no feed card. |
| `inspected_on` | string | yes | YYYY-MM-DD of the inspection. |
| `inspection_id` | string | yes | The `scaffold.ScaffoldInspection` record. |
| `next_due_on` | string | yes | YYYY-MM-DD the next inspection falls due. |
| `note` | string or null | no | A note, or null. |
| `record_id` | string | yes | The scaffold. |
| `result` | string | yes | pass, conditional or fail. |
| `tag` | string | yes | The tag the result gave. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "feed_policy": "none",
      "inspected_on": "2026-11-02",
      "inspection_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P4",
      "next_due_on": "2026-11-09",
      "note": null,
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2",
      "result": "pass",
      "tag": "green"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Scaffold.Inspected/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Scaffold.Inspected.v1"
}
```

## Scaffold.InspectionDue

The inspections-due job found the scaffold due or overdue (job only). Stream type `scaffold.Scaffold`.

- CloudEvents type: `tl.core.Scaffold.InspectionDue.v1`
- Ledger payload class: `ScaffoldInspectionDuePayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `at` | string or null | no | When it happened in the field; absent means the recorded time (D19). |
| `due_on` | string | yes | YYYY-MM-DD the inspection fell due. |
| `feed_policy` | string | yes | Always `none`: a scaffold makes no feed card. |
| `record_id` | string | yes | The scaffold. |
| `state` | string | yes | The workflow state of the scaffold when flagged. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "due_on": "2026-11-09",
      "feed_policy": "none",
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2",
      "state": "In Use"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Scaffold.InspectionDue/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Scaffold.InspectionDue.v1"
}
```

## Scaffold.Modified

The scaffold is being modified (also after a failed inspection). Stream type `scaffold.Scaffold`.

- CloudEvents type: `tl.core.Scaffold.Modified.v1`
- Ledger payload class: `ScaffoldModifiedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `at` | string or null | no | When it happened in the field; absent means the recorded time (D19). |
| `feed_policy` | string | yes | Always `none`: a scaffold makes no feed card. |
| `reason` | string | yes | Why it is being modified. |
| `record_id` | string | yes | The scaffold. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "feed_policy": "none",
      "reason": "Add a lift",
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Scaffold.Modified/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Scaffold.Modified.v1"
}
```

## Scaffold.Registered

A scaffold was registered from an approved scaffold request. Stream type `scaffold.Scaffold`.

- CloudEvents type: `tl.core.Scaffold.Registered.v1`
- Ledger payload class: `ScaffoldRegisteredPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `at` | string or null | no | When it happened in the field; absent means the recorded time (D19). |
| `elevation` | string or null | no | Elevation copied from the request, or null. |
| `feed_policy` | string | yes | Always `none`: a scaffold makes no feed card. |
| `for_record_id` | string or null | no | The record the request serves, or null. |
| `gridline` | string or null | no | Gridline copied from the request, or null. |
| `load_class` | string or null | no | Load class copied from the request, or null. |
| `location_text` | string or null | no | Where it stands, or null. |
| `record_id` | string | yes | The scaffold. |
| `request_id` | string | yes | The scaffold request. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "elevation": "+12.0",
      "feed_policy": "none",
      "for_record_id": null,
      "gridline": "C-4",
      "load_class": "Light",
      "location_text": "Unit 4, north face",
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2",
      "request_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P3"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Scaffold.Registered/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Scaffold.Registered.v1"
}
```

## Scaffold.Released

The scaffold was released for use. Stream type `scaffold.Scaffold`.

- CloudEvents type: `tl.core.Scaffold.Released.v1`
- Ledger payload class: `ScaffoldReleasedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `at` | string or null | no | When it happened in the field; absent means the recorded time (D19). |
| `feed_policy` | string | yes | Always `none`: a scaffold makes no feed card. |
| `record_id` | string | yes | The scaffold. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "feed_policy": "none",
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Scaffold.Released/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Scaffold.Released.v1"
}
```

## Scaffold.Removed

The scaffold was removed, or the request withdrawn before it stood. Stream type `scaffold.Scaffold`.

- CloudEvents type: `tl.core.Scaffold.Removed.v1`
- Ledger payload class: `ScaffoldRemovedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `at` | string or null | no | When it happened in the field; absent means the recorded time (D19). |
| `feed_policy` | string | yes | Always `none`: a scaffold makes no feed card. |
| `reason` | string or null | no | Why, or null. |
| `record_id` | string | yes | The scaffold. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "feed_policy": "none",
      "reason": null,
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Scaffold.Removed/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Scaffold.Removed.v1"
}
```

## ScanCode.Issued

A scan code was issued. Stream type `qr.ScanCode`.

- CloudEvents type: `tl.core.ScanCode.Issued.v1`
- Ledger payload class: `ScanCodeIssuedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `code_hash` | string | yes | SHA-256 of the code, 64 lower case hex characters. |
| `expires_on` | string or null | no | Last day the code works, or null. |
| `feed_policy` | string | yes | Always `none`: a scan code makes no feed card. |
| `label_text` | string or null | no | Text printed on the label, or null. |
| `record_id` | string | yes | The scan code. |
| `size` | string | yes | tag, card or sheet. |
| `target_id` | string | yes | The record the code opens. |
| `target_type` | string | yes | Record type of the target. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "code_hash": "0000000000000000000000000000000000000000000000000000000000000000",
      "expires_on": null,
      "feed_policy": "none",
      "label_text": "Pump P-101",
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2",
      "size": "tag",
      "target_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P3",
      "target_type": "engineering.Tag"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/ScanCode.Issued/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.ScanCode.Issued.v1"
}
```

## ScanCode.Revoked

A scan code was revoked. Stream type `qr.ScanCode`.

- CloudEvents type: `tl.core.ScanCode.Revoked.v1`
- Ledger payload class: `ScanCodeRevokedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `feed_policy` | string | yes | Always `none`: a scan code makes no feed card. |
| `reason` | string | yes | Why it was revoked. |
| `record_id` | string | yes | The scan code. |
| `replaced_by_id` | string or null | no | The scan code that replaces it, or null. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "feed_policy": "none",
      "reason": "Label lost",
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2",
      "replaced_by_id": null
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/ScanCode.Revoked/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.ScanCode.Revoked.v1"
}
```

## Schedule.Defined

A schedule was registered.

- CloudEvents type: `tl.core.Schedule.Defined.v1`
- Ledger payload class: `ScheduleDefinedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `code` | string | yes | The schedule's code. |
| `owner` | string or null | no | Who owns it. |
| `p6_project` | string or null | no | The P6 project short name to read, or null. |
| `schedule_type` | string | yes | baseline, current, look_ahead or what_if. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "code": "MAIN",
      "owner": "Planning",
      "p6_project": "DEMO-RACK",
      "schedule_type": "current"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Schedule.Defined/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Schedule.Defined.v1"
}
```

## Schedule.OrphansChecked

One run of the job that makes the links to a schedule's activities agree with its current snapshot (ADR-0015 section 5): activity references whose presence changed, links flagged stale (their activity is gone) and links restored (it came back). Written on the schedule's stream. A run does a bounded amount of work; complete is false when more is left and another run is queued.

- CloudEvents type: `tl.core.Schedule.OrphansChecked.v1`
- Ledger payload class: `ScheduleOrphansCheckedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `complete` | boolean | yes | True when nothing is left to do for this snapshot. |
| `links_flagged` | integer | yes | Links flagged stale in this run. |
| `links_restored` | integer | yes | Links restored in this run. |
| `refs_changed` | integer | yes | Activity references whose presence was changed in this run. |
| `snapshot_id` | string | yes | The current snapshot the run made the links agree with. |
| `snapshot_number` | integer | yes | Its number. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "complete": true,
      "links_flagged": 1,
      "links_restored": 0,
      "refs_changed": 1,
      "snapshot_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P6",
      "snapshot_number": 2
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Schedule.OrphansChecked/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Schedule.OrphansChecked.v1"
}
```

## Schedule.SnapshotPublished

A snapshot became the schedule's current one. Written on the schedule's stream.

- CloudEvents type: `tl.core.Schedule.SnapshotPublished.v1`
- Ledger payload class: `ScheduleSnapshotPublishedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `data_date` | string | yes | Its data date. |
| `orphan_check_queued` | boolean | yes | True: a job (schedule.flag_orphans) was queued to flag the links to activities that are not in the snapshot and to restore the ones that came back. Its events (Schedule.OrphansChecked) carry the totals. |
| `previous_snapshot_id` | string or null | no | The snapshot that was current before, or null. |
| `snapshot_id` | string | yes | The published snapshot. |
| `snapshot_number` | integer | yes | Its number. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "data_date": "2026-10-12T08:00",
      "orphan_check_queued": true,
      "previous_snapshot_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P6",
      "snapshot_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P6",
      "snapshot_number": 2
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Schedule.SnapshotPublished/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Schedule.SnapshotPublished.v1"
}
```

## ScheduleSnapshot.BuildFailed

A build attempt failed (a limit breach, a crash, a lease that ran out).

- CloudEvents type: `tl.core.ScheduleSnapshot.BuildFailed.v1`
- Ledger payload class: `ScheduleSnapshotBuildFailedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `attempt` | integer | yes | Attempt number. |
| `error_code` | string | yes | A short fixed code. |
| `error_message` | string | yes | Words for a person; no paths, no trace. |
| `final` | boolean | yes | True when no attempt is left. |
| `retry_at` | string or null | no | ISO-8601 UTC of the next attempt, or null. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "attempt": 1,
      "error_code": "xer_limit",
      "error_message": "reading the XER file broke the resource limits",
      "final": true,
      "retry_at": null
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/ScheduleSnapshot.BuildFailed/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.ScheduleSnapshot.BuildFailed.v1"
}
```

## ScheduleSnapshot.BuildStarted

A worker claimed the build.

- CloudEvents type: `tl.core.ScheduleSnapshot.BuildStarted.v1`
- Ledger payload class: `ScheduleSnapshotBuildStartedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `attempt` | integer | yes | Attempt number. |
| `lease_until` | string | yes | ISO-8601 UTC; the claim expires here. |
| `worker` | string | yes | The worker's id. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "attempt": 1,
      "lease_until": "2026-10-17T10:05:00Z",
      "worker": "host:1:abcdef"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/ScheduleSnapshot.BuildStarted/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.ScheduleSnapshot.BuildStarted.v1"
}
```

## ScheduleSnapshot.Built

The file was read and passed the XER document schema; the typed rows were written. The snapshot is Valid.

- CloudEvents type: `tl.core.ScheduleSnapshot.Built.v1`
- Ledger payload class: `ScheduleSnapshotBuiltPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `counts` | any | yes |  |
| `data_date` | string | yes | The project's data date, ISO local date-time. |
| `p6_project` | string | yes | The P6 project short name that was read. |
| `p6_version` | string | yes | The P6 version of the file. |
| `raw_file_id` | string | yes | The raw tables file. |
| `raw_sha256` | string | yes | SHA-256 of the uncompressed raw tables. |
| `report_file_id` | string | yes | The check report file. |
| `typed_sha256` | string | yes | SHA-256 of the canonical typed rows. |
| `warning_count` | integer | yes | Warnings of the check. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "counts": {
        "activities": 21,
        "calendars": 1,
        "codes": 21,
        "relationships": 23,
        "udfs": 12,
        "wbs": 4
      },
      "data_date": "2026-10-05T08:00",
      "p6_project": "DEMO-RACK",
      "p6_version": "20.12",
      "raw_file_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P6",
      "raw_sha256": "0000000000000000000000000000000000000000000000000000000000000000",
      "report_file_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P6",
      "typed_sha256": "0000000000000000000000000000000000000000000000000000000000000000",
      "warning_count": 0
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/ScheduleSnapshot.Built/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.ScheduleSnapshot.Built.v1"
}
```

## ScheduleSnapshot.Defined

A snapshot was opened for a schedule; the XER file is attached next.

- CloudEvents type: `tl.core.ScheduleSnapshot.Defined.v1`
- Ledger payload class: `ScheduleSnapshotDefinedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `number` | integer | yes | The snapshot's number in the schedule. |
| `p6_project_option` | string or null | no | The P6 project asked for, or null. |
| `schedule_code` | string | yes | Its code. |
| `schedule_id` | string | yes | The schedule. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "number": 1,
      "p6_project_option": null,
      "schedule_code": "MAIN",
      "schedule_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P6"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/ScheduleSnapshot.Defined/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.ScheduleSnapshot.Defined.v1"
}
```

## ScheduleSnapshot.MadeCurrent

A snapshot was made the schedule's current one. Written on the snapshot's stream next to the workflow move.

- CloudEvents type: `tl.core.ScheduleSnapshot.MadeCurrent.v1`
- Ledger payload class: `ScheduleSnapshotMadeCurrentPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `orphan_check_queued` | boolean | yes | True: the job that flags and restores the links to activities was queued. |
| `previous_snapshot_id` | string or null | no | The snapshot that was current before, or null. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "orphan_check_queued": true,
      "previous_snapshot_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P6"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/ScheduleSnapshot.MadeCurrent/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.ScheduleSnapshot.MadeCurrent.v1"
}
```

## ScheduleSnapshot.Queued

The build of a snapshot was queued: the XER file is fixed.

- CloudEvents type: `tl.core.ScheduleSnapshot.Queued.v1`
- Ledger payload class: `ScheduleSnapshotQueuedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `requested_by` | string | yes | The actor who asked. |
| `source_file_id` | string | yes | The XER file. |
| `source_name` | string | yes | Display name of the file. |
| `source_sha256` | string | yes | SHA-256 of the file. |
| `source_size` | integer | yes | Bytes. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "requested_by": "user:demo",
      "source_file_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P6",
      "source_name": "rack-2026-10-05.xer",
      "source_sha256": "0000000000000000000000000000000000000000000000000000000000000000",
      "source_size": 7496
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/ScheduleSnapshot.Queued/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.ScheduleSnapshot.Queued.v1"
}
```

## ScheduleSnapshot.Rejected

The file was read and is not a valid schedule snapshot (or could not be read): the snapshot is Invalid and no rows were written.

- CloudEvents type: `tl.core.ScheduleSnapshot.Rejected.v1`
- Ledger payload class: `ScheduleSnapshotRejectedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `error_count` | integer | yes | Errors. |
| `first_codes` | any | yes |  |
| `outcome` | string | yes | invalid (read, but it fails the document schema) or refused (could not be read). |
| `report_file_id` | string | yes | The report file. |
| `warning_count` | integer | yes | Warnings. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "error_count": 1,
      "first_codes": [
        "missing_table"
      ],
      "outcome": "invalid",
      "report_file_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P6",
      "warning_count": 0
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/ScheduleSnapshot.Rejected/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.ScheduleSnapshot.Rejected.v1"
}
```

## Schema.EffectiveChanged

The effective schema of a scope changed.

- CloudEvents type: `tl.core.Schema.EffectiveChanged.v1`
- Ledger payload class: `SchemaEffectiveChangedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `effective_schema_hash` | string | yes | New hash. |
| `packages` | array or null | no | Adopted packages as name@version. |
| `previous_hash` | string or null | no | Previous hash; null the first time. |
| `scope` | string | yes | Scope id. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "effective_schema_hash": "9f2c",
      "packages": [
        "co.acme.engineering@3.2.0"
      ],
      "previous_hash": null,
      "scope": "project:P123"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Schema.EffectiveChanged/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Schema.EffectiveChanged.v1"
}
```

## SchemaPackage.Analysed

The classification and impact reports of the draft were made, for the content with the stated hash.

- CloudEvents type: `tl.core.SchemaPackage.Analysed.v1`
- Ledger payload class: `SchemaPackageAnalysedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `base_ref` | string or null | no | name@version the change was compared with, or null for a first version. |
| `classification` | any | yes |  |
| `classification_digest` | string | yes | The digest of the classification report. |
| `content_sha256` | string | yes | The content hash the reports were made for. |
| `impact` | any | yes |  |
| `impact_sha256` | string | yes | SHA-256 of the canonical JSON of the impact report. |
| `worst_class` | string | yes | The worst class of the change. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "base_ref": "co.acme.engineering@3.2.0",
      "classification": {
        "worst": "additive"
      },
      "classification_digest": "1111111111111111111111111111111111111111111111111111111111111111",
      "content_sha256": "0000000000000000000000000000000000000000000000000000000000000000",
      "impact": {
        "sections": []
      },
      "impact_sha256": "2222222222222222222222222222222222222222222222222222222222222222",
      "worst_class": "additive"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/SchemaPackage.Analysed/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.SchemaPackage.Analysed.v1"
}
```

## SchemaPackage.Approved

An administrator approved the package, having read the classification report with this digest.

- CloudEvents type: `tl.core.SchemaPackage.Approved.v1`
- Ledger payload class: `SchemaPackageApprovedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `approver` | string | yes | The approving administrator. |
| `classification_digest` | string | yes | The digest of the classification report approved. |
| `comment` | string or null | no | A remark, or null. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "approver": "user:admin",
      "classification_digest": "1111111111111111111111111111111111111111111111111111111111111111",
      "comment": null
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/SchemaPackage.Approved/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.SchemaPackage.Approved.v1"
}
```

## SchemaPackage.ChangesRequested

A reviewer sent the package back to Draft.

- CloudEvents type: `tl.core.SchemaPackage.ChangesRequested.v1`
- Ledger payload class: `SchemaPackageChangesRequestedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `reason` | string | yes | What must change. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "reason": "Say what seat_leak_class measures."
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/SchemaPackage.ChangesRequested/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.SchemaPackage.ChangesRequested.v1"
}
```

## SchemaPackage.Deprecated

A published version was deprecated: projects that pinned it keep it, nobody can adopt it.

- CloudEvents type: `tl.core.SchemaPackage.Deprecated.v1`
- Ledger payload class: `SchemaPackageDeprecatedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `reason` | string | yes | Why. |
| `replacement` | string or null | no | name@version that replaces it, or null. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "reason": "Superseded by 3.3.0.",
      "replacement": "co.acme.engineering@3.3.0"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/SchemaPackage.Deprecated/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.SchemaPackage.Deprecated.v1"
}
```

## SchemaPackage.Drafted

A package version was drafted. The content is the package YAML, at most 262144 bytes.

- CloudEvents type: `tl.core.SchemaPackage.Drafted.v1`
- Ledger payload class: `SchemaPackageDraftedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `changelog` | string or null | no | What the author says changed, or null. |
| `content` | string | yes | The package YAML. |
| `content_sha256` | string | yes | SHA-256 of the content. |
| `drafted_by` | string | yes | The actor that drafted it. |
| `kind` | string | yes | company, extension or project. |
| `package` | string | yes | Package name. |
| `package_title` | string or null | no | The title the package gives itself, or null. |
| `project` | string or null | no | The project of an extension or project package, or null. |
| `version` | string | yes | Package version. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "changelog": "Adds seat_leak_class.",
      "content": "package: co.acme.engineering\n",
      "content_sha256": "0000000000000000000000000000000000000000000000000000000000000000",
      "drafted_by": "user:rgarcia",
      "kind": "company",
      "package": "co.acme.engineering",
      "package_title": null,
      "project": null,
      "version": "3.3.0"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/SchemaPackage.Drafted/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.SchemaPackage.Drafted.v1"
}
```

## SchemaPackage.Published

A schema package version was published.

- CloudEvents type: `tl.core.SchemaPackage.Published.v1`
- Ledger payload class: `SchemaPackagePublishedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `auto_adopted` | array or null | no | Projects whose pin moved to this version by publication. |
| `content_sha256` | string or null | no | SHA-256 of the package content. |
| `kind` | string or null | no | company, extension or project. |
| `package` | string | yes | Package name. |
| `record_id` | string or null | no | The `schemareg.SchemaPackage` record, when the registry module published it. |
| `version` | string | yes | Package version. |
| `worst_class` | string or null | no | The worst class of the change the version makes (additive, constraining, ...). |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "package": "co.acme.engineering",
      "version": "3.2.0"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/SchemaPackage.Published/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.SchemaPackage.Published.v1"
}
```

## SchemaPackage.Retired

A deprecated version was retired: it is out of every effective schema.

- CloudEvents type: `tl.core.SchemaPackage.Retired.v1`
- Ledger payload class: `SchemaPackageRetiredPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `reason` | string | yes | Why. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "reason": "No project pins it."
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/SchemaPackage.Retired/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.SchemaPackage.Retired.v1"
}
```

## SchemaPackage.Revised

The author changed the content of a draft. Any earlier analysis no longer holds.

- CloudEvents type: `tl.core.SchemaPackage.Revised.v1`
- Ledger payload class: `SchemaPackageRevisedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `changelog` | string or null | no | What the author says changed, or null. |
| `content` | string | yes | The package YAML. |
| `content_sha256` | string | yes | SHA-256 of the content. |
| `package_title` | string or null | no | The title the package gives itself, or null. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "changelog": null,
      "content": "package: co.acme.engineering\n",
      "content_sha256": "0000000000000000000000000000000000000000000000000000000000000000",
      "package_title": null
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/SchemaPackage.Revised/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.SchemaPackage.Revised.v1"
}
```

## SchemaPackage.Submitted

The author sent the package to review.

- CloudEvents type: `tl.core.SchemaPackage.Submitted.v1`
- Ledger payload class: `SchemaPackageSubmittedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `classification_digest` | string | yes | The digest of the classification report the reviewer will read. |
| `submitted_by` | string | yes | The actor that submitted it. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "classification_digest": "1111111111111111111111111111111111111111111111111111111111111111",
      "submitted_by": "user:rgarcia"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/SchemaPackage.Submitted/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.SchemaPackage.Submitted.v1"
}
```

## Scope.Added

A scope was added to a model. Stream type `models.Scope`.

- CloudEvents type: `tl.core.Scope.Added.v1`
- Ledger payload class: `ScopeAddedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `document_id` | string or null | no | The document when stored; null when external. |
| `feed_policy` | string | yes | Always `none`: a model record makes no feed card. |
| `link_id` | string or null | no | The record the scope stands for, or null. |
| `locator` | string or null | no | The https address when external; null when stored. |
| `model_id` | string | yes | The model. |
| `record_id` | string | yes | The scope. |
| `storage` | string | yes | stored or external. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "document_id": null,
      "feed_policy": "none",
      "link_id": null,
      "locator": "https://files.example.com/plant/unit-1.ifc",
      "model_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2",
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "storage": "external"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Scope.Added/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Scope.Added.v1"
}
```

## Scope.Retired

A scope was taken out of use. Stream type `models.Scope`.

- CloudEvents type: `tl.core.Scope.Retired.v1`
- Ledger payload class: `ScopeRetiredPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `feed_policy` | string | yes | Always `none`: a model record makes no feed card. |
| `reason` | string | yes | Why it was retired. |
| `record_id` | string | yes | The scope. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "feed_policy": "none",
      "reason": "Work pack closed",
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P5"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Scope.Retired/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Scope.Retired.v1"
}
```

## ScopeItem.Created

A scope item was created.

- CloudEvents type: `tl.core.ScopeItem.Created.v1`
- Ledger payload class: `ScopeItemCreatedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `commodity` | string | yes | Code of the code list `Commodity`. |
| `cwp_id` | string or null | no | The CWP, or null. |
| `description` | string or null | no | What the item is, or null. |
| `est_hours` | string or null | no | Decimal text with one decimal, or null. |
| `feed_policy` | string | yes | The feed policy the handler fixed when it wrote the event; always "none" (no feed card). |
| `qty` | string or null | no | Decimal text, or null. |
| `uom` | string or null | no | Code of `UnitOfMeasure`, or null. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "commodity": "piping",
      "cwp_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P1",
      "description": "Spool 14",
      "est_hours": "8.0",
      "feed_policy": "none",
      "qty": "12.0",
      "uom": "m"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/ScopeItem.Created/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.ScopeItem.Created.v1"
}
```

## ScopeItem.Revised

Fields of a scope item changed.

- CloudEvents type: `tl.core.ScopeItem.Revised.v1`
- Ledger payload class: `ScopeItemRevisedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `changes` | any | yes |  |
| `feed_policy` | string | yes | The feed policy the handler fixed when it wrote the event; always "none" (no feed card). |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "changes": {
        "qty": [
          "12.0",
          "14.0"
        ]
      },
      "feed_policy": "none"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/ScopeItem.Revised/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.ScopeItem.Revised.v1"
}
```

## Setting.Changed

One key was set, or reset to what the layer above gives, at one layer. The stream is `setting:<layer>:<key>`. A change with `applies_at` in the future takes effect then (and not before): resolution is time-based, so no job applies it.

- CloudEvents type: `tl.core.Setting.Changed.v1`
- Ledger payload class: `SettingChangedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `accept_risk` | boolean or null | no | The person confirmed "I accept the risk" (a `dangerous` key). |
| `applies_at` | string or null | no | When the change takes effect, if later than the time it was recorded. |
| `key` | string | yes | The setting key. |
| `layer` | string | yes | `company`, `project:<id>` or `user:<id>`. |
| `new_value` | any | no | The new value; null with `reset` true. |
| `old_set` | boolean or null | no | Whether the layer held a value of its own before (false: it was inheriting). |
| `old_value` | any | no | The value the layer held when the change was recorded (null when it held none). |
| `reason` | string or null | no | Why. Required for `advanced` and `dangerous` keys. |
| `reset` | boolean or null | no | True when the layer goes back to inheriting. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "accept_risk": false,
      "applies_at": null,
      "key": "feed.reactions.enabled",
      "layer": "project:P123",
      "new_value": false,
      "old_set": false,
      "old_value": null,
      "reason": null,
      "reset": false
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Setting.Changed/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Setting.Changed.v1"
}
```

## Setting.Locked

The company locked a key for its projects, unlocked it, or changed the bounds projects must keep to. The stream is `setting:company:<key>`.

- CloudEvents type: `tl.core.Setting.Locked.v1`
- Ledger payload class: `SettingLockedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `bounds` | any | no | Limits for project values: `minimum`, `maximum` and/or `choices`; null for none. |
| `key` | string | yes |  |
| `layer` | string | yes | Always `company`; only the company layer locks or bounds a key. |
| `locked` | boolean | yes | True when projects may not override the key. |
| `reason` | string | yes |  |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "bounds": null,
      "key": "ai.agents.default_mode",
      "layer": "company",
      "locked": true,
      "reason": "Company policy: agents propose, people decide"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Setting.Locked/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Setting.Locked.v1"
}
```

## Standard.Closed

A registry entry was superseded by another or retired; it stays resolvable for history.

- CloudEvents type: `tl.core.Standard.Closed.v1`
- Ledger payload class: `StandardClosedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `effective_to` | string or null | no | ISO date the entry stops applying. |
| `lifecycle` | string | yes | superseded or retired. |
| `reason` | string | yes | Why. |
| `superseded_by` | string or null | no | Record id of the entry that replaced this one. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "effective_to": "2027-01-01",
      "lifecycle": "superseded",
      "reason": "Edition 2 replaces the pattern",
      "superseded_by": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P6"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Standard.Closed/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Standard.Closed.v1"
}
```

## Standard.Defined

A registry entry (a code list, a mnemonic or a numbering pattern) was defined.

- CloudEvents type: `tl.core.Standard.Defined.v1`
- Ledger payload class: `StandardDefinedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `adoption` | string or null | no | mandatory, default or optional. |
| `code` | string | yes | The entry's code within its kind. |
| `data` | any | no | Kind-specific content. |
| `definition` | string or null | no | What the entry means or governs. |
| `edition` | string | yes | The standards edition that supplied it. |
| `effective_from` | string or null | no | ISO date from which the entry applies. |
| `effective_to` | string or null | no | ISO date after which it no longer applies. |
| `kind` | string | yes | code_list, mnemonic or numbering_pattern. |
| `label` | string | yes | Display name or meaning. |
| `owner` | string or null | no | Steward of the entry. |
| `value_list_policy` | string or null | no | Code lists only: closed, extensible or project_defined. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "adoption": "mandatory",
      "code": "FV",
      "data": {
        "class_hint": "ControlValve"
      },
      "definition": null,
      "edition": "co.acme.standards@1.0.0",
      "effective_from": null,
      "effective_to": null,
      "kind": "mnemonic",
      "label": "Flow control valve",
      "owner": "role:standards-steward",
      "value_list_policy": null
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Standard.Defined/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Standard.Defined.v1"
}
```

## Step.Added

An attempt of a step was added, or a step the traveler left out was included. Stream type `route.Traveler`.

- CloudEvents type: `tl.core.Step.Added.v1`
- Ledger payload class: `StepAddedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `added_by` | string | yes | The account id of who added it. |
| `at` | string or null | no | When it happened in the field; absent means the recorded time. |
| `attempt` | integer | yes | The attempt added, from 1. |
| `cause_ref` | string | yes | The record that calls for it. |
| `feed_policy` | string | yes | Always `none`: a traveler makes no feed card. |
| `quantity_planned` | string or null | no | Decimal text, the planned quantity of the step. |
| `record_id` | string | yes | The traveler. |
| `step_key` | string | yes | The step. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "added_by": "user:sue",
      "attempt": 2,
      "cause_ref": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "feed_policy": "none",
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2",
      "step_key": "fit"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Step.Added/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Step.Added.v1"
}
```

## Step.ConfirmRefused

A controller refused to confirm a recorded step; the attempt fails and the next opens. Stream type `route.Traveler`.

- CloudEvents type: `tl.core.Step.ConfirmRefused.v1`
- Ledger payload class: `StepConfirmRefusedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `at` | string or null | no | When it happened in the field; absent means the recorded time. |
| `attempt` | integer | yes | The attempt refused. |
| `feed_policy` | string | yes | Always `none`: a traveler makes no feed card. |
| `reason` | string | yes | Why, at most 300 characters. |
| `record_id` | string | yes | The traveler. |
| `refused_by` | string | yes | The account id of who refused. |
| `step_key` | string | yes | The step. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "attempt": 1,
      "feed_policy": "none",
      "reason": "Wrong spool",
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2",
      "refused_by": "user:sue",
      "step_key": "fit"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Step.ConfirmRefused/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Step.ConfirmRefused.v1"
}
```

## Step.Confirmed

A recorded step was confirmed by a controller. Stream type `route.Traveler`.

- CloudEvents type: `tl.core.Step.Confirmed.v1`
- Ledger payload class: `StepConfirmedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `assignment_id` | string or null | no | The assignment the confirmation came through, or null. |
| `at` | string or null | no | When it happened in the field; absent means the recorded time. |
| `attempt` | integer | yes | The attempt. |
| `attest` | any | no | Object {hash, counts}: the sign code and counts of what the signature covers; left out when none. |
| `confirmed_by` | string | yes | The account id of who confirmed. |
| `feed_policy` | string | yes | Always `none`: a traveler makes no feed card. |
| `record_id` | string | yes | The traveler. |
| `seen_fact_event_ids` | any | yes |  |
| `step_key` | string | yes | The step. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "assignment_id": null,
      "attempt": 1,
      "confirmed_by": "user:sue",
      "feed_policy": "none",
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2",
      "seen_fact_event_ids": [
        "01J9Z6Q4W3X2Y1V0T9S8R7Q6P4"
      ],
      "step_key": "fit"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Step.Confirmed/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Step.Confirmed.v1"
}
```

## Step.Held

A step was held (a tightening act): no one may record it until the hold is lifted. Stream type `route.Traveler`.

- CloudEvents type: `tl.core.Step.Held.v1`
- Ledger payload class: `StepHeldPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `at` | string or null | no | When it happened in the field; absent means the recorded time. |
| `attempt` | integer | yes | The attempt. |
| `feed_policy` | string | yes | Always `none`: a traveler makes no feed card. |
| `held_by` | string | yes | The account id of who held it. |
| `reason` | string | yes | Why, at most 300 characters. |
| `record_id` | string | yes | The traveler. |
| `step_key` | string | yes | The step. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "attempt": 1,
      "feed_policy": "none",
      "held_by": "user:rob",
      "reason": "Wrong gasket",
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2",
      "step_key": "fit"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Step.Held/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Step.Held.v1"
}
```

## Step.HoldLifted

A hold on a step was lifted. Stream type `route.Traveler`.

- CloudEvents type: `tl.core.Step.HoldLifted.v1`
- Ledger payload class: `StepHoldLiftedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `at` | string or null | no | When it happened in the field; absent means the recorded time. |
| `attempt` | integer | yes | The attempt. |
| `feed_policy` | string | yes | Always `none`: a traveler makes no feed card. |
| `lifted_by` | string | yes | The account id of who lifted it. |
| `reason` | string | yes | Why, at most 300 characters. |
| `record_id` | string | yes | The traveler. |
| `step_key` | string | yes | The step. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "attempt": 1,
      "feed_policy": "none",
      "lifted_by": "user:sue",
      "reason": "Gasket replaced",
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2",
      "step_key": "fit"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Step.HoldLifted/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Step.HoldLifted.v1"
}
```

## Step.Recorded

A step was done: a fact, written under the actor session. Stream type `route.Traveler`.

- CloudEvents type: `tl.core.Step.Recorded.v1`
- Ledger payload class: `StepRecordedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `assignment_id` | string or null | no | The assignment it was recorded under, or null. |
| `attempt` | integer | yes | The attempt, from 1. |
| `done_at` | string | yes | When it was done in the field (valid time). |
| `evidence` | any | no | Object {submission_id?, file_ids?, lot_ids?}, or null. |
| `feed_policy` | string | yes | Always `none`: a traveler makes no feed card. |
| `proposal` | any | no | Object {id, proposer} when an accepted proposal wrote it, or null. |
| `quantity` | string or null | no | Decimal text, or null. |
| `record_id` | string | yes | The traveler. |
| `recorded_by` | string | yes | The account id the server stamped from the session. |
| `step_key` | string | yes | The step. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "assignment_id": null,
      "attempt": 1,
      "done_at": "2026-12-02T09:30:00Z",
      "evidence": null,
      "feed_policy": "none",
      "proposal": null,
      "quantity": "12",
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2",
      "recorded_by": "user:rob",
      "step_key": "fit"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Step.Recorded/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Step.Recorded.v1"
}
```

## Step.Waived

A step was waived: it needs no work and earns no credit. Stream type `route.Traveler`.

- CloudEvents type: `tl.core.Step.Waived.v1`
- Ledger payload class: `StepWaivedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `at` | string or null | no | When it happened in the field; absent means the recorded time. |
| `attempt` | integer | yes | The attempt. |
| `attest` | any | no | Object {hash, counts}: the sign code and counts of what the signature covers; left out when none. |
| `feed_policy` | string | yes | Always `none`: a traveler makes no feed card. |
| `reason` | string | yes | Why, at most 300 characters. |
| `record_id` | string | yes | The traveler. |
| `step_key` | string | yes | The step. |
| `waived_by` | string | yes | The account id of who waived it. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "attempt": 1,
      "feed_policy": "none",
      "reason": "Not needed",
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2",
      "step_key": "fit",
      "waived_by": "user:sue"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Step.Waived/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Step.Waived.v1"
}
```

## StockLot.Defined

A stock lot was made for one line of an accepted receipt. Stream type `materials.StockLot`.

- CloudEvents type: `tl.core.StockLot.Defined.v1`
- Ledger payload class: `StockLotDefinedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `heat_no` | string or null | no | Heat number; null when the item has none. |
| `project_item_id` | string | yes | Record id of the project item. |
| `receipt_id` | string | yes | Record id of the receipt. |
| `receipt_line` | integer | yes | Line number on the receipt. |
| `uom` | string | yes | Unit of measure of the lot (`StockUom`). |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "heat_no": "H12345",
      "project_item_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P3",
      "receipt_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P6",
      "receipt_line": 1,
      "uom": "EA"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/StockLot.Defined/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.StockLot.Defined.v1"
}
```

## StockLot.Moved

Stock moved: one movement of a lot. The single movement event (ADR-0022); `kind` says what happened. Never shown in the feed. Delivered to webhook subscribers, which filter on `kind`. Stream type `materials.StockLot`.

- CloudEvents type: `tl.core.StockLot.Moved.v1`
- Ledger payload class: `StockLotMovedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `cost_code_id` | string or null | no | Record id of the cost code an issue is charged to; null when none. |
| `direction` | string or null | no | in or out; adjust only. |
| `feed_policy` | string | yes | Always `none`: a movement does not appear in the feed. |
| `from_location_id` | string or null | no | Record id of the location stock leaves; null when none. |
| `iwp_id` | string or null | no | Record id of the work package, copied from the MTO line; null when none. |
| `kind` | string | yes | receive, issue, transfer, return, adjust, scrap, reserve or unreserve. |
| `mto_line_id` | string or null | no | Record id of the MTO line a reserve, unreserve or issue refers to; null when none. |
| `person` | string or null | no | Who took the stock (name or account); null when none. |
| `qty` | string | yes | Quantity moved, decimal text, greater than zero, at most 3 decimals. |
| `reason` | string or null | no | Reason code for adjust and scrap (`MovementReason`), or free text; null when none. |
| `requisition_id` | string or null | no | Record id of the requisition that asked for the issue; null when none. |
| `to_location_id` | string or null | no | Record id of the location stock enters; null when none. |
| `uom` | string | yes | Unit of measure; equals the lot's (`StockUom`). |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "cost_code_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P7",
      "feed_policy": "none",
      "from_location_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2",
      "iwp_id": null,
      "kind": "issue",
      "mto_line_id": null,
      "person": "R. Singh",
      "qty": "4.000",
      "reason": null,
      "requisition_id": null,
      "to_location_id": null,
      "uom": "EA"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/StockLot.Moved/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.StockLot.Moved.v1"
}
```

## Submission.Accepted

A submitted form was accepted by a controller. Stream type `forms.Submission`.

- CloudEvents type: `tl.core.Submission.Accepted.v1`
- Ledger payload class: `SubmissionAcceptedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `feed_policy` | string | yes | Always `none`: no feed card. |
| `note` | string or null | no | The reviewer's note, or null. |
| `record_id` | string | yes | The submission. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "feed_policy": "none",
      "note": null,
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Submission.Accepted/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Submission.Accepted.v1"
}
```

## Submission.DraftDiscarded

A draft submission was discarded. Stream type `forms.Submission`.

- CloudEvents type: `tl.core.Submission.DraftDiscarded.v1`
- Ledger payload class: `SubmissionDraftDiscardedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `feed_policy` | string | yes | Always `none`: no feed card. |
| `record_id` | string | yes | The submission. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "feed_policy": "none",
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Submission.DraftDiscarded/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Submission.DraftDiscarded.v1"
}
```

## Submission.DraftSaved

A draft of a submission was saved. The first save starts the stream. Stream type `forms.Submission`.

- CloudEvents type: `tl.core.Submission.DraftSaved.v1`
- Ledger payload class: `SubmissionDraftSavedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `answer_class` | string or null | no | Confidentiality class of the answers. |
| `answers` | any | no | List of answers `{q, value, note}`. |
| `feed_policy` | string | yes | Always `none`: no feed card. |
| `record_id` | string | yes | The submission. |
| `save_no` | integer | yes | How many times the draft has been saved, counting this save. |
| `subject_id` | string or null | no | The confidentiality subject, or null. |
| `template_hash` | string or null | no | The content hash of that version. |
| `template_id` | string or null | no | The template record. |
| `template_version` | integer or null | no | The template version. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "answer_class": null,
      "answers": [
        {
          "note": null,
          "q": "q1",
          "value": "yes"
        }
      ],
      "feed_policy": "none",
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2",
      "save_no": 1,
      "subject_id": null,
      "template_hash": "abababababababababababababababababababababababababababababababab",
      "template_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P3",
      "template_version": 1
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Submission.DraftSaved/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Submission.DraftSaved.v1"
}
```

## Submission.Returned

A submitted form was returned to its author by a controller. Stream type `forms.Submission`.

- CloudEvents type: `tl.core.Submission.Returned.v1`
- Ledger payload class: `SubmissionReturnedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `feed_policy` | string | yes | Always `none`: no feed card. |
| `note` | string | yes | Why it was returned. |
| `record_id` | string | yes | The submission. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "feed_policy": "none",
      "note": "Section 2 is unclear",
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Submission.Returned/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Submission.Returned.v1"
}
```

## Submission.Submitted

A submission was submitted. It may be the first event of its stream. Stream type `forms.Submission`.

- CloudEvents type: `tl.core.Submission.Submitted.v1`
- Ledger payload class: `SubmissionSubmittedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `answer_class` | string or null | no | Confidentiality class of the answers. |
| `answers` | any | no | List of answers `{q, value, note}`. |
| `feed_policy` | string | yes | Always `none`: no feed card. |
| `record_id` | string | yes | The submission. |
| `subject_id` | string or null | no | The confidentiality subject, or null. |
| `submitted_on` | string | yes | YYYY-MM-DD. |
| `template_hash` | string or null | no | The content hash of that version. |
| `template_id` | string or null | no | The template record. |
| `template_version` | integer or null | no | The template version. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "answer_class": null,
      "answers": [
        {
          "note": null,
          "q": "q1",
          "value": "yes"
        }
      ],
      "feed_policy": "none",
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2",
      "subject_id": null,
      "submitted_on": "2026-12-01",
      "template_hash": "abababababababababababababababababababababababababababababababab",
      "template_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P3",
      "template_version": 1
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Submission.Submitted/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Submission.Submitted.v1"
}
```

## Submission.Voided

A submitted, accepted or returned form was voided by a controller. Stream type `forms.Submission`.

- CloudEvents type: `tl.core.Submission.Voided.v1`
- Ledger payload class: `SubmissionVoidedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `feed_policy` | string | yes | Always `none`: no feed card. |
| `reason` | string | yes | Why it was voided. |
| `record_id` | string | yes | The submission. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "feed_policy": "none",
      "reason": "Entered on the wrong form",
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Submission.Voided/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Submission.Voided.v1"
}
```

## System.CertificateWithdrawn

A signature of a subsystem was withdrawn; the step has a new attempt. Stream type `completions.System`.

- CloudEvents type: `tl.core.System.CertificateWithdrawn.v1`
- Ledger payload class: `SystemCertificateWithdrawnPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `at` | string or null | no | When it happened in the field; absent means the recorded time. |
| `attempt` | integer | yes | The attempt whose signature is withdrawn. |
| `reason` | string | yes | Why. |
| `record_id` | string | yes | The record. |
| `step_key` | string | yes | The signed step. |
| `traveler_id` | string | yes | The turnover traveler. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "attempt": 1,
      "reason": "signed against the wrong sheet",
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2",
      "step_key": "mc",
      "traveler_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P3"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/System.CertificateWithdrawn/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.System.CertificateWithdrawn.v1"
}
```

## System.Created

A system or subsystem was created. Stream type `completions.System`.

- CloudEvents type: `tl.core.System.Created.v1`
- Ledger payload class: `SystemCreatedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `at` | string or null | no | When it happened in the field; absent means the recorded time. |
| `key` | string | yes | The client's number. |
| `kind` | string | yes | system or subsystem. |
| `parent_id` | string or null | no | The system of a subsystem, or null. |
| `record_id` | string | yes | The record. |
| `title` | string | yes | The title. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "key": "200",
      "kind": "system",
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2",
      "title": "Cooling water"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/System.Created/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.System.Created.v1"
}
```

## Tag.Defined

A tag was created, with its number parsed into segments and its class.

- CloudEvents type: `tl.core.Tag.Defined.v1`
- Ledger payload class: `TagDefinedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `area` | string or null | no | The area or unit segment. |
| `bound_psets` | any | no | Pset names the class binds to the tag. |
| `class_code` | string or null | no | Code of the tag's class; null until classified. |
| `conformance` | string or null | no | Conformance of the new tag: ok, warning, nonconformant or waived. |
| `effective_schema_hash` | string or null | no | Hash of the effective schema in force. |
| `mnemonic` | string or null | no | The mnemonic segment. |
| `number` | string | yes | The tag number. |
| `number_status` | string | yes | ok or violation. |
| `origin` | string | yes | created, import, rename, split or merge. |
| `pattern_code` | string or null | no | Code of the numbering pattern the number was checked against. |
| `segments` | any | no | Every parsed segment by name. |
| `sequence` | integer or null | no | The sequence segment. |
| `supersedes` | any | no | Record ids of the tags this one replaces. |
| `violations` | any | no | The problems found in the number. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "area": "47",
      "bound_psets": [
        "valve_data"
      ],
      "class_code": "ControlValve",
      "conformance": "nonconformant",
      "effective_schema_hash": "9f2c",
      "mnemonic": "FV",
      "number": "47-FV-1001",
      "number_status": "ok",
      "origin": "created",
      "pattern_code": "tag",
      "segments": {
        "area": "47",
        "mnemonic": "FV",
        "seq": "1001"
      },
      "sequence": 1001,
      "supersedes": [],
      "violations": []
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Tag.Defined/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Tag.Defined.v1"
}
```

## Tag.Reclassified

A tag moved to another class; the new class may bind other property sets.

- CloudEvents type: `tl.core.Tag.Reclassified.v1`
- Ledger payload class: `TagReclassifiedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `bound_psets` | any | no | Pset names the new class binds. |
| `conformance` | string or null | no | Conformance after the change. |
| `effective_schema_hash` | string or null | no | Hash of the effective schema in force. |
| `from_class` | string or null | no | The previous class code; null when the tag had none. |
| `reason` | string or null | no | Why. |
| `to_class` | string | yes | The new class code. |

### Sample delivered event

```json
{
  "data": {
    "changes": {
      "class_code": [
        "ManualValve",
        "ControlValve"
      ]
    },
    "detail": {
      "bound_psets": [
        "valve_data"
      ],
      "conformance": "nonconformant",
      "effective_schema_hash": "9f2c",
      "from_class": "ManualValve",
      "reason": "Actuator added",
      "to_class": "ControlValve"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Tag.Reclassified/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Tag.Reclassified.v1"
}
```

## Tag.Superseded

A tag was replaced by one or more others (a rename, a split or a merge); it stays in the ledger as history.

- CloudEvents type: `tl.core.Tag.Superseded.v1`
- Ledger payload class: `TagSupersededPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `operation` | string | yes | rename, split or merge. |
| `reason` | string | yes | Why. |
| `superseded_by` | any | yes |  |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "operation": "rename",
      "reason": "P&ID revision 3 renumbers the loop",
      "superseded_by": [
        "01J9Z6Q4W3X2Y1V0T9S8R7Q6P6"
      ]
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Tag.Superseded/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Tag.Superseded.v1"
}
```

## TagClass.Closed

A tag class was retired; tags already of that class keep it.

- CloudEvents type: `tl.core.TagClass.Closed.v1`
- Ledger payload class: `TagClassClosedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `lifecycle` | string | yes | superseded or retired. |
| `reason` | string | yes | Why. |
| `superseded_by` | string or null | no | Record id of the class that replaced this one. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "lifecycle": "retired",
      "reason": "Merged into ControlValve",
      "superseded_by": null
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/TagClass.Closed/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.TagClass.Closed.v1"
}
```

## TagClass.Defined

A tag class was defined.

- CloudEvents type: `tl.core.TagClass.Defined.v1`
- Ledger payload class: `TagClassDefinedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `code` | string | yes | The class code. |
| `edition` | string | yes | The standards edition that supplied the class. |
| `family` | string | yes | instrument, valve, pump, line, equipment, cable or other. |
| `itr_templates` | any | no | ITR template references. |
| `label` | string | yes | Display name. |
| `mnemonics` | any | no | Mnemonic codes that normally identify this class. |
| `required_psets` | any | no | Pset names a tag of this class must carry. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "code": "ControlValve",
      "edition": "co.acme.standards@1.0.0",
      "family": "valve",
      "itr_templates": [
        "ITR-VALVE-01"
      ],
      "label": "Control valve",
      "mnemonics": [
        "FV"
      ],
      "required_psets": [
        "valve_data"
      ]
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/TagClass.Defined/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.TagClass.Defined.v1"
}
```

## TagClass.Revised

A tag class changed. Adding a required pset is a constraining change: existing tags are flagged, not rewritten.

- CloudEvents type: `tl.core.TagClass.Revised.v1`
- Ledger payload class: `TagClassRevisedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `changes` | any | yes |  |
| `reason` | string | yes | Why it changed. |

### Sample delivered event

```json
{
  "data": {
    "changes": {
      "required_psets": [
        [
          "valve_data"
        ],
        [
          "valve_data",
          "safety_data"
        ]
      ]
    },
    "detail": {
      "changes": {
        "required_psets": [
          [
            "valve_data"
          ],
          [
            "valve_data",
            "safety_data"
          ]
        ]
      },
      "reason": "SIS valves need safety data"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/TagClass.Revised/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.TagClass.Revised.v1"
}
```

## Technical.Answered

The answer to a Technical item was recorded, with the answerer's statement on cost and schedule. A cost or schedule impact of `yes` is what the RFI to Commercial escalation rule listens for.

- CloudEvents type: `tl.core.Technical.Answered.v1`
- Ledger payload class: `TechnicalAnsweredPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `answer` | string | yes | The answer, plain text. |
| `answer_item_id` | string or null | no | Record id of the item that carries the answer, when there is one. |
| `answered_on` | string | yes | ISO date of the answer. |
| `answering_revision_id` | string or null | no | Record id of the document revision that answers, when there is one. |
| `cost_impact` | string | yes | yes, no or unknown. |
| `date_reason` | string or null | no | Why the date is before the day it was recorded; null when it is that day. |
| `feed_policy` | string or null | no | full, minimal or none: what the feed shows (the domain's policy at the time). |
| `feed_text` | string or null | no | The line of the feed card when the policy is full or minimal. |
| `schedule_impact` | string | yes | yes, no or unknown. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "answer": "Re-route as proposed; revision C follows",
      "answer_item_id": null,
      "answered_on": "2026-10-20",
      "answering_revision_id": null,
      "cost_impact": "yes",
      "date_reason": null,
      "schedule_impact": "no"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Technical.Answered/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Technical.Answered.v1"
}
```

## Technical.Defined

A Technical item (RFI, technical query or deviation request) was raised. It follows the `Correspondence.Defined` event of the same item in the same append and holds the domain data.

- CloudEvents type: `tl.core.Technical.Defined.v1`
- Ledger payload class: `TechnicalDefinedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `discipline` | string or null | no | Discipline code. |
| `potential_cost_impact` | string | yes | yes, no or unknown. |
| `potential_schedule_impact` | string | yes | yes, no or unknown. |
| `proposed_solution` | string or null | no | What the raiser proposes. |
| `question` | string | yes | The question, or the deviation to be accepted. |
| `required_by` | string or null | no | ISO date an answer is needed. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "discipline": "M",
      "potential_cost_impact": "unknown",
      "potential_schedule_impact": "no",
      "proposed_solution": "Re-route the line above the beam",
      "question": "The isometric clashes with beam B12; confirm the routing",
      "required_by": "2026-10-30"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Technical.Defined/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Technical.Defined.v1"
}
```

## Technical.Reissued

A rejected Technical item went back to internal review to be issued again. The answer and the judgement of the round before are cleared from the current state; the events keep them.

- CloudEvents type: `tl.core.Technical.Reissued.v1`
- Ledger payload class: `TechnicalReissuedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `reason` | string | yes | Why it is issued again. |
| `round` | integer | yes | The number of the round that starts, counting the first issue as 1. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "reason": "Names beam B12 and B13",
      "round": 2
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Technical.Reissued/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Technical.Reissued.v1"
}
```

## Technical.Reviewed

The raiser accepted or rejected the answer. A rejected answer is re-issued with `Technical.Reissued`.

- CloudEvents type: `tl.core.Technical.Reviewed.v1`
- Ledger payload class: `TechnicalReviewedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `decision` | string | yes | accepted or rejected. |
| `note` | string or null | no | Remark on accepting, or why the answer was rejected. |
| `reviewed_on` | string | yes | ISO date. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "decision": "rejected",
      "note": "The answer does not say which beam",
      "reviewed_on": "2026-10-21"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Technical.Reviewed/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Technical.Reviewed.v1"
}
```

## Technical.Updated

The domain fields of a Technical item that is a draft or in internal review changed.

- CloudEvents type: `tl.core.Technical.Updated.v1`
- Ledger payload class: `TechnicalUpdatedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `changes` | any | yes |  |
| `reason` | string or null | no | Why it changed. |

### Sample delivered event

```json
{
  "data": {
    "changes": {
      "required_by": [
        "2026-10-30",
        "2026-11-06"
      ]
    },
    "detail": {
      "changes": {
        "required_by": [
          "2026-10-30",
          "2026-11-06"
        ]
      },
      "reason": null
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Technical.Updated/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Technical.Updated.v1"
}
```

## Template.Created

A form template was created as a draft. Stream type `forms.Template`.

- CloudEvents type: `tl.core.Template.Created.v1`
- Ledger payload class: `TemplateCreatedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `accepts_as` | any | no | List of command names, or null. |
| `answer_class` | string or null | no | internal, restricted or privileged; null means internal. |
| `bound_record_type` | string or null | no | Record type it is bound to, or null. |
| `channels` | any | no | List of channels, `web` and `message`; omitted means `["web"]`. |
| `feed_policy` | string | yes | Always `none`: no feed card. |
| `field_count` | integer | yes | Number of fields. |
| `form_code` | string or null | no | The code a route step names the form by, or null. |
| `form_fields` | any | yes |  |
| `format_version` | integer | yes | Document format, 1, 2 or 3. |
| `intake` | string or null | no | public, or null. |
| `numbering_code` | string or null | no | Two to four capitals that number the lineage, or null. |
| `package_id` | string or null | no | The schema package that brought the template, or null. |
| `package_version` | string or null | no | The version of that package, or null. |
| `purpose` | string or null | no | request or sign_on, or null. |
| `record_id` | string | yes | The template. |
| `supersedes_id` | string or null | no | The template it replaces, or null. |
| `version` | integer | yes | Version number. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "accepts_as": null,
      "answer_class": null,
      "bound_record_type": null,
      "feed_policy": "none",
      "field_count": 1,
      "form_code": null,
      "form_fields": [
        {
          "choices": null,
          "fails_when": null,
          "id": "q1",
          "kind": "yes_no_na",
          "max": null,
          "min": null,
          "required": true,
          "text": "Guard fitted?",
          "unit": null
        }
      ],
      "format_version": 2,
      "intake": null,
      "purpose": null,
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2",
      "supersedes_id": null,
      "version": 1
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Template.Created/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Template.Created.v1"
}
```

## Template.Edited

A draft template was edited; only the fields that changed are present. Stream type `forms.Template`.

- CloudEvents type: `tl.core.Template.Edited.v1`
- Ledger payload class: `TemplateEditedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `changes` | any | yes |  |
| `feed_policy` | string | yes | Always `none`: no feed card. |
| `record_id` | string | yes | The template. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "changes": {
        "field_count": [
          1,
          2
        ]
      },
      "feed_policy": "none",
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Template.Edited/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Template.Edited.v1"
}
```

## Template.Published

A draft template was published; its content hash is fixed. Stream type `forms.Template`.

- CloudEvents type: `tl.core.Template.Published.v1`
- Ledger payload class: `TemplatePublishedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `content_hash` | string | yes | SHA-256 of the canonical fields and format. |
| `feed_policy` | string | yes | Always `none`: no feed card. |
| `published_on` | string | yes | YYYY-MM-DD. |
| `record_id` | string | yes | The template. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "content_hash": "abababababababababababababababababababababababababababababababab",
      "feed_policy": "none",
      "published_on": "2026-12-01",
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Template.Published/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Template.Published.v1"
}
```

## Template.Retired

A draft or published template was retired. Stream type `forms.Template`.

- CloudEvents type: `tl.core.Template.Retired.v1`
- Ledger payload class: `TemplateRetiredPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `feed_policy` | string | yes | Always `none`: no feed card. |
| `record_id` | string | yes | The template. |
| `retired_on` | string | yes | YYYY-MM-DD. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "feed_policy": "none",
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2",
      "retired_on": "2026-12-09"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Template.Retired/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Template.Retired.v1"
}
```

## Thread.Dispatched

A slash command in a thread was confirmed and its commands ran, in the same transaction as the message of kind `dispatch` that carries the command line. `results` lists the commands, `link_ids` the `dispatched_from` links from created records back to the thread's record. Each command's own events carry the source `thread:<record id>`, the correlation id `dispatch:<message id>` and this message's event as their cause.

- CloudEvents type: `tl.core.Thread.Dispatched.v1`
- Ledger payload class: `ThreadDispatchedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `link_ids` | array or null | no |  |
| `message_id` | string | yes |  |
| `record_id` | string | yes |  |
| `results` | array or null | no |  |
| `summary` | string or null | no | One line for the result card. |
| `verb` | string | yes | The slash command verb (`link`, `status`, `raise`, `dispatch`, `notify`, `remind`, `summarise`...). |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "link_ids": [
        "01J9Z6Q4W3X2Y1V0T9S8R7Q6P8"
      ],
      "message_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P6",
      "results": [
        {
          "command_type": "CreateRecord",
          "key": "P123-REC-0044",
          "stream_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P7",
          "version": 1
        }
      ],
      "summary": "Created P123-REC-0044",
      "verb": "raise"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Thread.Dispatched/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Thread.Dispatched.v1"
}
```

## Thread.MessageEdited

The author replaced the body of a message. The payload is a full replacement of the body, the mentions and the record references; the earlier text stays in the ledger.

- CloudEvents type: `tl.core.Thread.MessageEdited.v1`
- Ledger payload class: `ThreadMessageEditedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `body` | string | yes |  |
| `mentions` | array or null | no |  |
| `message_id` | string | yes |  |
| `record_id` | string | yes |  |
| `record_refs` | array or null | no |  |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "body": "Flanges short for W019 and W020 @lchen",
      "mentions": [
        "lchen"
      ],
      "message_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P6",
      "record_refs": []
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Thread.MessageEdited/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Thread.MessageEdited.v1"
}
```

## Thread.MessagePosted

A message was posted in a record thread. The first message of a record creates the thread stream and also carries `record_creator`, the actor that created the record, who joins the participants.

- CloudEvents type: `tl.core.Thread.MessagePosted.v1`
- Ledger payload class: `ThreadMessagePostedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `author` | string | yes |  |
| `binding_id` | string or null | no | The channel binding the message came through; present only with `via`. A binding id, never an address and never a record id. |
| `body` | string | yes |  |
| `kind` | string | yes | What a message is. A person's message is `message`; the others are written by the server. |
| `mentions` | array or null | no |  |
| `message_id` | string | yes |  |
| `record_creator` | string or null | no | First message of the thread only; the actor that created the record. |
| `record_id` | string | yes |  |
| `record_refs` | array or null | no |  |
| `via` | string or null | no | How the message came in when it did not come from the web: `sms` or `chat` (P2-FIELD). Absent for a message written in the web, the TUI or the API. The thread never holds an address. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "author": "user:rgarcia",
      "body": "Flanges short for W019 @lchen",
      "kind": "message",
      "mentions": [
        "lchen"
      ],
      "message_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "record_creator": "user:mlee",
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P6",
      "record_refs": []
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Thread.MessagePosted/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Thread.MessagePosted.v1"
}
```

## Thread.MessageRetracted

The author retracted a message. The projection keeps a tombstone row and drops the body.

- CloudEvents type: `tl.core.Thread.MessageRetracted.v1`
- Ledger payload class: `ThreadMessageRetractedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `message_id` | string | yes |  |
| `reason` | string | yes | Why the message was retracted. |
| `record_id` | string | yes |  |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "message_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "reason": "Wrong record",
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P6"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Thread.MessageRetracted/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Thread.MessageRetracted.v1"
}
```

## Transmittal.Defined

A transmittal was drafted with the revisions it carries and its recipients.

- CloudEvents type: `tl.core.Transmittal.Defined.v1`
- Ledger payload class: `TransmittalDefinedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `direction` | string | yes | outgoing or incoming. |
| `due_date` | string or null | no | ISO date an answer is due. |
| `items` | any | yes |  |
| `number` | string | yes | The transmittal number. |
| `purpose` | string | yes | Why it is sent. |
| `recipients` | any | yes |  |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "direction": "outgoing",
      "due_date": "2026-10-27",
      "items": [
        {
          "document_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
          "document_number": "ISO-1234",
          "issue_status": "IFC",
          "revision_code": "B",
          "revision_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P6"
        }
      ],
      "number": "TRN-0001",
      "purpose": "for_construction",
      "recipients": [
        {
          "email": null,
          "name": "Site document control",
          "organisation": "Acme Construction"
        }
      ]
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Transmittal.Defined/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Transmittal.Defined.v1"
}
```

## Transmittal.Issued

A transmittal was issued to its recipients.

- CloudEvents type: `tl.core.Transmittal.Issued.v1`
- Ledger payload class: `TransmittalIssuedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `date_reason` | string or null | no | Why the date is before the day it was recorded; null when it is that day. |
| `issued_on` | string | yes | ISO date of the issue. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "date_reason": null,
      "issued_on": "2026-10-13"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Transmittal.Issued/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Transmittal.Issued.v1"
}
```

## Transmittal.ResponseRecorded

The recipients answered a transmittal.

- CloudEvents type: `tl.core.Transmittal.ResponseRecorded.v1`
- Ledger payload class: `TransmittalResponseRecordedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `date_reason` | string or null | no | Why the date is before the day it was recorded; null when it is that day. |
| `responded_on` | string | yes | ISO date of the answer. |
| `response_code` | string | yes | approved, approved_with_comments, rejected or noted. |
| `response_note` | string or null | no | Free text that came with the answer. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "date_reason": null,
      "responded_on": "2026-10-20",
      "response_code": "approved",
      "response_note": null
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Transmittal.ResponseRecorded/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Transmittal.ResponseRecorded.v1"
}
```

## Traveler.Created

A traveler was created. Stream type `route.Traveler`.

- CloudEvents type: `tl.core.Traveler.Created.v1`
- Ledger payload class: `TravelerCreatedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `activity_ref` | string or null | no | The schedule activity, or null. |
| `at` | string or null | no | When it happened in the field; absent means the recorded time. |
| `created_by` | string | yes | Actor text of who created it. |
| `feed_policy` | string | yes | Always `none`: a traveler makes no feed card. |
| `gate_inspections` | any | yes |  |
| `inputs` | any | yes |  |
| `location_ref` | string or null | no | The location, or null. |
| `record_id` | string | yes | The traveler. |
| `route_hash` | string | yes | The pinned hash, 64 hex digits. |
| `route_id` | string | yes | The route. |
| `route_package` | string | yes | The package, name@version. |
| `route_version` | integer | yes | The pinned version. |
| `steps` | any | yes |  |
| `subject_class` | string or null | no | The class of the subject when the traveler was made; absent means internal. |
| `subject_id` | string | yes | The record carried. |
| `subject_type` | string | yes | Its record type. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "activity_ref": null,
      "created_by": "user:uma",
      "feed_policy": "none",
      "gate_inspections": {},
      "inputs": {
        "length": "12"
      },
      "location_ref": null,
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2",
      "route_hash": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
      "route_id": "pipe-spool",
      "route_package": "co.acme.routes@1.0.0",
      "route_version": 1,
      "steps": [
        {
          "included": true,
          "key": "fit",
          "reason": "always"
        }
      ],
      "subject_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P3",
      "subject_type": "awp.ScopeItem"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Traveler.Created/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Traveler.Created.v1"
}
```

## Traveler.LocationSet

Where the carried thing is, said by a person. Stream type `route.Traveler`. It changes no step, readiness or credit.

- CloudEvents type: `tl.core.Traveler.LocationSet.v1`
- Ledger payload class: `TravelerLocationSetPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `at` | string or null | no | When it happened in the field; absent means the recorded time. |
| `feed_policy` | string | yes | Always `none`: a traveler makes no feed card. |
| `location_ref` | string | yes | The location, at most 40 characters. |
| `record_id` | string | yes | The traveler. |
| `set_by` | string | yes | The account id of who said it. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "feed_policy": "none",
      "location_ref": "Grid B4",
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2",
      "set_by": "user:rob"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Traveler.LocationSet/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Traveler.LocationSet.v1"
}
```

## Traveler.Reconfigured

A traveler was moved to another version of its route and to the values its subject has now. No step with work or an assignment is removed or redefined. Stream type `route.Traveler`.

- CloudEvents type: `tl.core.Traveler.Reconfigured.v1`
- Ledger payload class: `TravelerReconfiguredPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `added` | any | yes |  |
| `at` | string or null | no | When it happened in the field; absent means the recorded time. |
| `changed` | any | yes |  |
| `dropped` | any | yes |  |
| `earned_after` | string or null | no | The earned fraction after, as `n/d`, or null. |
| `earned_before` | string or null | no | The earned fraction before, as `n/d`, or null. |
| `feed_policy` | string | yes | Always `none`: a traveler makes no feed card. |
| `from_package` | string | yes | The package before, name@version. |
| `from_version` | integer | yes | The route version before. |
| `gate_inspections` | any | yes |  |
| `kept` | any | yes |  |
| `reason` | string | yes | Why, at most 300 characters. |
| `reconfigured_by` | string | yes | The account id of who did it. |
| `record_id` | string | yes | The traveler. |
| `route_hash` | string | yes | The hash of the route as composed, 64 hex digits. |
| `route_package` | string | yes | The package now, name@version. |
| `route_version` | integer | yes | The route version now. |
| `steps` | any | yes |  |
| `subject_id` | string | yes | The record carried. |
| `subject_type` | string | yes | Its record type. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "added": [],
      "changed": [
        "fit"
      ],
      "dropped": [],
      "earned_after": "0",
      "earned_before": "0",
      "feed_policy": "none",
      "from_package": "co.acme.routes@1.0.0",
      "from_version": 1,
      "gate_inspections": {},
      "kept": [],
      "reason": "New revision",
      "reconfigured_by": "user:sue",
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2",
      "route_hash": "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
      "route_package": "co.acme.routes@1.1.0",
      "route_version": 2,
      "steps": [
        {
          "included": true,
          "key": "fit",
          "reason": null
        }
      ],
      "subject_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P3",
      "subject_type": "awp.ScopeItem"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Traveler.Reconfigured/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Traveler.Reconfigured.v1"
}
```

## Traveler.Voided

A traveler was voided. Stream type `route.Traveler`.

- CloudEvents type: `tl.core.Traveler.Voided.v1`
- Ledger payload class: `TravelerVoidedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `at` | string or null | no | When it happened in the field; absent means the recorded time. |
| `feed_policy` | string | yes | Always `none`: a traveler makes no feed card. |
| `reason` | string | yes | Why, at most 300 characters. |
| `record_id` | string | yes | The traveler. |
| `voided_by` | string | yes | The account id of who voided it. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "feed_policy": "none",
      "reason": "Wrong item",
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2",
      "voided_by": "user:sue"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Traveler.Voided/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Traveler.Voided.v1"
}
```

## TypeRegistration.Deprecated

The owner retired a version. Existing instances stay readable and editable; no new instance can be created.

- CloudEvents type: `tl.core.TypeRegistration.Deprecated.v1`
- Ledger payload class: `TypeRegistrationDeprecatedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `reason` | string | yes | Why. |
| `type_ref` | string | yes | The deprecated version. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "reason": "superseded by 2.0.0",
      "type_ref": "co.acme.LiftPlan@1.0.0"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/TypeRegistration.Deprecated/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.TypeRegistration.Deprecated.v1"
}
```

## TypeRegistration.Quarantined

A type package failed validation, or its files changed under a version that is already registered. The report lists every problem (`kind`, `path`, `detail`). A conflict never removes a registration that is already active.

- CloudEvents type: `tl.core.TypeRegistration.Quarantined.v1`
- Ledger payload class: `TypeRegistrationQuarantinedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `content_hash` | string | yes | sha256 over the canonical `type.lock` form of the files as found. |
| `location_uri` | string | yes | Where the package files are. |
| `report` | any | yes |  |
| `type_ref` | string | yes | `<namespace>.<name>@<version>`, or `invalid:<relative path>` when the path is not a package path. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "content_hash": "4d1c0a0f9f43b3a0a0f3a6a6b9d3f0a5c8e5d9b2f1a7c3e6d4b8a2f9c1e7d0b3",
      "location_uri": "file:///srv/types/co.acme/LiftPlan/1.0.1",
      "report": [
        {
          "detail": "examples/bad.json: 'risk_class' is not one of ['low', 'medium', 'high']",
          "kind": "example",
          "path": "examples/bad.json"
        }
      ],
      "type_ref": "co.acme.LiftPlan@1.0.1"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/TypeRegistration.Quarantined/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.TypeRegistration.Quarantined.v1"
}
```

## TypeRegistration.Registered

A type package validated and was registered. The package files stay where they are; this event holds metadata only. `content_hash` is the sha256 of the canonical bytes of the package's `type.lock`.

- CloudEvents type: `tl.core.TypeRegistration.Registered.v1`
- Ledger payload class: `TypeRegistrationRegisteredPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `content_hash` | string | yes | sha256 over the canonical bytes of `type.lock`. |
| `index_fields` | array or null | no | Slots annotated `tl:index`: the query contract. |
| `location_uri` | string | yes | Where the package files are, for example `file:///srv/types/co.acme/LiftPlan/1.0.0`. |
| `name` | string | yes | Type name, UpperCamelCase, for example `LiftPlan`. |
| `namespace` | string | yes | Namespace, dotted lower-case segments, for example `co.acme`. |
| `owner` | string | yes | Actor that registered the package. |
| `schema_hash` | string | yes | Hash of the compiled class: the schema a stored body validated against. |
| `status` | string | yes | `active` for this event. |
| `storage_mode` | string | yes | `managed` or `object-backed` in v0. |
| `type_ref` | string | yes | `<namespace>.<name>@<version>`. |
| `version` | string | yes | Semantic version `MAJOR.MINOR.PATCH`. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "content_hash": "4d1c0a0f9f43b3a0a0f3a6a6b9d3f0a5c8e5d9b2f1a7c3e6d4b8a2f9c1e7d0b3",
      "index_fields": [
        "crane",
        "lift_date",
        "risk_class"
      ],
      "location_uri": "file:///srv/types/co.acme/LiftPlan/1.0.0",
      "name": "LiftPlan",
      "namespace": "co.acme",
      "owner": "user:alice",
      "schema_hash": "7a3b1c0d9e8f7a6b5c4d3e2f1a0b9c8d7e6f5a4b3c2d1e0f9a8b7c6d5e4f3a2b",
      "status": "active",
      "storage_mode": "object-backed",
      "type_ref": "co.acme.LiftPlan@1.0.0",
      "version": "1.0.0"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/TypeRegistration.Registered/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.TypeRegistration.Registered.v1"
}
```

## Viewpoint.Recorded

A viewpoint was saved. Stream type `models.Viewpoint`.

- CloudEvents type: `tl.core.Viewpoint.Recorded.v1`
- Ledger payload class: `ViewpointRecordedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `feed_policy` | string | yes | Always `none`: a model record makes no feed card. |
| `fragment` | string or null | no | The canonical fragment string, or null. |
| `guid` | string or null | no | The viewer's identifier, or null. |
| `model_id` | string | yes | The model. |
| `model_scope_id` | string or null | no | The scope, or null. |
| `record_id` | string | yes | The viewpoint. |
| `revision_id` | string or null | no | The pinned revision, or null. |
| `scope_document_id` | string or null | no | The pinned scope's own document, copied from the scope by the writer; null when none. |
| `viewpoint` | string | yes | The viewpoint JSON text. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "feed_policy": "none",
      "fragment": null,
      "guid": null,
      "model_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2",
      "model_scope_id": null,
      "record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P6",
      "revision_id": null,
      "scope_document_id": null,
      "viewpoint": "{}"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Viewpoint.Recorded/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Viewpoint.Recorded.v1"
}
```

## WBSNode.BudgetRolledUp

The rollup job found a new budget figure for a node.

- CloudEvents type: `tl.core.WBSNode.BudgetRolledUp.v1`
- Ledger payload class: `WBSNodeBudgetRolledUpPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `as_of_seq` | integer | yes | The ledger `seq` the run read. |
| `by_cost_code` | any | yes |  |
| `feed_policy` | string | yes | The feed policy the handler fixed when it wrote the event; always "none" (no feed card). |
| `run_id` | string | yes | The id of the run. |
| `total` | string | yes | Budget hours of the node, decimal text with one decimal (`"1250.0"`). |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "as_of_seq": 1204,
      "by_cost_code": [
        {
          "cost_code_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P7",
          "value": "750.0"
        },
        {
          "cost_code_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P8",
          "value": "500.0"
        }
      ],
      "feed_policy": "none",
      "run_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
      "total": "1250.0"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/WBSNode.BudgetRolledUp/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.WBSNode.BudgetRolledUp.v1"
}
```

## WBSNode.CostCodesMapped

The cost code allocation of a leaf node was replaced.

- CloudEvents type: `tl.core.WBSNode.CostCodesMapped.v1`
- Ledger payload class: `WBSNodeCostCodesMappedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `allocations` | any | yes |  |
| `feed_policy` | string | yes | The feed policy the handler fixed when it wrote the event; always "none" (no feed card). |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "allocations": [
        {
          "code": "4210-PIP-WLD",
          "cost_code_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P7",
          "percent": "60.00"
        },
        {
          "code": "4210-PIP-ERC",
          "cost_code_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P8",
          "percent": "40.00"
        }
      ],
      "feed_policy": "none"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/WBSNode.CostCodesMapped/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.WBSNode.CostCodesMapped.v1"
}
```

## WBSNode.Defined

A WBS node was defined.

- CloudEvents type: `tl.core.WBSNode.Defined.v1`
- Ledger payload class: `WBSNodeDefinedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `code` | string | yes | The node code. |
| `depth` | integer | yes | Levels below the root, 0 to 7. |
| `feed_policy` | string | yes | The feed policy the handler fixed when it wrote the event; always "none" (no feed card). |
| `parent_id` | string or null | no | The parent node, or null at the root. |
| `position` | integer | yes | Place among the siblings, from 1. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "code": "1.2.3",
      "depth": 2,
      "feed_policy": "none",
      "parent_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P6",
      "position": 1
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/WBSNode.Defined/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.WBSNode.Defined.v1"
}
```

## WBSNode.Reinstated

A retired WBS node was reinstated (a reload after a compensated load).

- CloudEvents type: `tl.core.WBSNode.Reinstated.v1`
- Ledger payload class: `WBSNodeReinstatedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `feed_policy` | string | yes | The feed policy the handler fixed when it wrote the event; always "none" (no feed card). |
| `reason` | string | yes | Why the node was reinstated. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "feed_policy": "none",
      "reason": "Reloaded after compensation"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/WBSNode.Reinstated/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.WBSNode.Reinstated.v1"
}
```

## WBSNode.Retired

A WBS node was retired.

- CloudEvents type: `tl.core.WBSNode.Retired.v1`
- Ledger payload class: `WBSNodeRetiredPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `feed_policy` | string | yes | The feed policy the handler fixed when it wrote the event; always "none" (no feed card). |
| `reason` | string | yes | Why the node was retired. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "feed_policy": "none",
      "reason": "Merged into 1.2.4"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/WBSNode.Retired/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.WBSNode.Retired.v1"
}
```

## WBSNode.Revised

A WBS node was renamed, moved or re-ordered.

- CloudEvents type: `tl.core.WBSNode.Revised.v1`
- Ledger payload class: `WBSNodeRevisedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `changes` | any | yes |  |
| `feed_policy` | string | yes | The feed policy the handler fixed when it wrote the event; always "none" (no feed card). |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "changes": {
        "position": [
          1,
          2
        ]
      },
      "feed_policy": "none"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/WBSNode.Revised/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.WBSNode.Revised.v1"
}
```

## Waiver.Approved

An administrator approved the waiver; the effective schema of the project changes.

- CloudEvents type: `tl.core.Waiver.Approved.v1`
- Ledger payload class: `WaiverApprovedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `approver` | string | yes | The approving administrator. |
| `comment` | string or null | no | A remark, or null. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "approver": "user:admin",
      "comment": null
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Waiver.Approved/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Waiver.Approved.v1"
}
```

## Waiver.Requested

Someone asked to relax one property for a project until a date.

- CloudEvents type: `tl.core.Waiver.Requested.v1`
- Ledger payload class: `WaiverRequestedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `expires` | string | yes | Last day it holds, YYYY-MM-DD. |
| `number` | integer | yes | 1 for the first waiver of the path in the project. |
| `path` | string | yes | The property path. |
| `project` | string | yes | The project id. |
| `reason` | string | yes | Why. |
| `requested_by` | string | yes | The actor that asked. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "expires": "2027-03-31",
      "number": 1,
      "path": "psets.valve_data.size_in",
      "project": "P123",
      "reason": "Legacy valves have no size on record.",
      "requested_by": "user:rgarcia"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Waiver.Requested/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Waiver.Requested.v1"
}
```

## Waiver.Revoked

An administrator revoked the waiver (or refused a request).

- CloudEvents type: `tl.core.Waiver.Revoked.v1`
- Ledger payload class: `WaiverRevokedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `reason` | string | yes | Why. |
| `revoked_by` | string | yes | The administrator. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "reason": "The data was corrected.",
      "revoked_by": "user:admin"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Waiver.Revoked/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Waiver.Revoked.v1"
}
```

## WebhookSubscription.Created

A webhook subscription was created. The signing secret is held outside the ledger.

- CloudEvents type: `tl.core.WebhookSubscription.Created.v1`
- Ledger payload class: `WebhookSubscriptionCreatedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `event_schema_version` | string or null | no | Schema pin. |
| `expires_at` | string or null | no | ISO-8601 time after which the subscription stops. |
| `filter` | any | yes |  |
| `integration_app` | string or null | no | Integration app. |
| `name` | string | yes | Label. |
| `owner` | string | yes | Owner actor. |
| `payload_mode` | string | yes | thin, delta or full. |
| `secret_id` | string | yes | Id of the first signing secret (not the secret). |
| `subscription_id` | string | yes | Subscription id. |
| `target_url` | string | yes | Receiver URL. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "event_schema_version": "v1",
      "expires_at": null,
      "filter": {
        "event_types": [
          "Workflow.Transitioned"
        ],
        "transitions": [
          "* -> Issued"
        ]
      },
      "integration_app": null,
      "name": "NDE requests",
      "owner": "user:jsmith",
      "payload_mode": "delta",
      "secret_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PB",
      "subscription_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PA",
      "target_url": "https://nde.example.net/hooks/tl"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/WebhookSubscription.Created/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.WebhookSubscription.Created.v1"
}
```

## WebhookSubscription.Disabled

A subscription stopped receiving events.

- CloudEvents type: `tl.core.WebhookSubscription.Disabled.v1`
- Ledger payload class: `WebhookSubscriptionDisabledPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `detail` | string or null | no | Free-text detail, for example the failure counts. |
| `reason` | string | yes | owner or sustained_failure. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "detail": "5 deliveries dead-lettered since the last success",
      "reason": "sustained_failure"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/WebhookSubscription.Disabled/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.WebhookSubscription.Disabled.v1"
}
```

## WebhookSubscription.Enabled

A disabled subscription started receiving events again, from this event on.

- CloudEvents type: `tl.core.WebhookSubscription.Enabled.v1`
- Ledger payload class: `WebhookSubscriptionEnabledPayload`
- Version: 1

### Payload fields

No fields.

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {},
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/WebhookSubscription.Enabled/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.WebhookSubscription.Enabled.v1"
}
```

## WebhookSubscription.SecretRotated

A new signing secret was issued; the previous one keeps signing until the overlap ends.

- CloudEvents type: `tl.core.WebhookSubscription.SecretRotated.v1`
- Ledger payload class: `WebhookSubscriptionSecretRotatedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `previous_expires_at` | string or null | no | ISO-8601 time when the previous secret stops signing. |
| `previous_secret_id` | string or null | no | Id of the secret that is being replaced. |
| `secret_id` | string | yes | Id of the new secret (not the secret). |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "previous_expires_at": "2026-10-10T03:14:07.000000Z",
      "previous_secret_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PC",
      "secret_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PB"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/WebhookSubscription.SecretRotated/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.WebhookSubscription.SecretRotated.v1"
}
```

## WebhookSubscription.Updated

A subscription's name, target, filter or payload mode changed.

- CloudEvents type: `tl.core.WebhookSubscription.Updated.v1`
- Ledger payload class: `WebhookSubscriptionUpdatedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `changes` | any | yes |  |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "changes": {
        "payload_mode": [
          "thin",
          "delta"
        ]
      }
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/WebhookSubscription.Updated/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.WebhookSubscription.Updated.v1"
}
```

## WeeklyPlan.Closed

The weekly plan was closed with its percent plan complete.

- CloudEvents type: `tl.core.WeeklyPlan.Closed.v1`
- Ledger payload class: `WeeklyPlanClosedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `at` | string or null | no | UTC timestamp the plan was closed. |
| `ppc` | string | yes | Percent plan complete, decimal text with one decimal. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "at": "2026-11-06T17:00:00Z",
      "ppc": "75.0"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/WeeklyPlan.Closed/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.WeeklyPlan.Closed.v1"
}
```

## WeeklyPlan.IwpCommitted

A foreman committed an interim work package to the week.

- CloudEvents type: `tl.core.WeeklyPlan.IwpCommitted.v1`
- Ledger payload class: `WeeklyPlanIwpCommittedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `at` | string or null | no | UTC timestamp of the commitment. |
| `committed_hours` | string | yes | Decimal text with one decimal. |
| `feed_policy` | string | yes | The feed policy the handler fixed when it wrote the event; always "none" (no feed card). |
| `foreman` | string | yes | The foreman, actor text (at most 64 characters). |
| `iwp_id` | string | yes | The IWP committed. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "at": "2026-11-02T08:30:00Z",
      "committed_hours": "40.0",
      "feed_policy": "none",
      "foreman": "user:ana",
      "iwp_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P1"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/WeeklyPlan.IwpCommitted/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.WeeklyPlan.IwpCommitted.v1"
}
```

## WeeklyPlan.Opened

A weekly plan was opened for a project week.

- CloudEvents type: `tl.core.WeeklyPlan.Opened.v1`
- Ledger payload class: `WeeklyPlanOpenedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `at` | string or null | no | UTC timestamp the plan was opened. |
| `feed_policy` | string | yes | The feed policy the handler fixed when it wrote the event; always "none" (no feed card). |
| `week` | string | yes | The ISO week, `YYYY-Www`. |
| `week_start` | string | yes | The Monday of the week, `YYYY-MM-DD`. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "at": "2026-11-02T08:00:00Z",
      "feed_policy": "none",
      "week": "2026-W45",
      "week_start": "2026-11-02"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/WeeklyPlan.Opened/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.WeeklyPlan.Opened.v1"
}
```

## WeeklyPlan.OutcomeRecorded

The outcome of one commitment was recorded: done, or missed with a reason.

- CloudEvents type: `tl.core.WeeklyPlan.OutcomeRecorded.v1`
- Ledger payload class: `WeeklyPlanOutcomeRecordedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `at` | string or null | no | UTC timestamp the outcome was recorded. |
| `feed_policy` | string | yes | The feed policy the handler fixed when it wrote the event; always "none" (no feed card). |
| `iwp_id` | string | yes | The IWP. |
| `miss_reason` | string or null | no | Code of the code list `MissReason` when the outcome is `missed`, else null. |
| `outcome` | string | yes | `done` or `missed`. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "at": "2026-11-06T16:00:00Z",
      "feed_policy": "none",
      "iwp_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P1",
      "miss_reason": "Weather",
      "outcome": "missed"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/WeeklyPlan.OutcomeRecorded/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.WeeklyPlan.OutcomeRecorded.v1"
}
```

## WorkOrder.Assigned

A work order was assigned. Stream type `requisitions.WorkOrder` (the work order's own stream); `requisition_id` is in every payload.

- CloudEvents type: `tl.core.WorkOrder.Assigned.v1`
- Ledger payload class: `WorkOrderAssignedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `assigned_to` | string | yes | An actor or free text, at most 120 characters. |
| `at` | string or null | no | UTC time the fact happened; null means the time it was recorded (valid time, ADR-0026). |
| `feed_policy` | string or null | no | The feed policy the handler fixed when it wrote the event; always "none" (no feed card). |
| `requisition_id` | string | yes | The requisition. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "assigned_to": "user:ana",
      "at": "2026-11-02T08:00:00Z",
      "feed_policy": "none",
      "requisition_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P1"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/WorkOrder.Assigned/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.WorkOrder.Assigned.v1"
}
```

## WorkOrder.Closed

A completed work order was closed. Stream type `requisitions.WorkOrder` (the work order's own stream); `requisition_id` is in every payload.

- CloudEvents type: `tl.core.WorkOrder.Closed.v1`
- Ledger payload class: `WorkOrderClosedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `at` | string or null | no | UTC time the fact happened; null means the time it was recorded (valid time, ADR-0026). |
| `requisition_id` | string | yes | The requisition. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "at": "2026-11-02T08:00:00Z",
      "requisition_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P1"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/WorkOrder.Closed/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.WorkOrder.Closed.v1"
}
```

## WorkOrder.Completed

Work on a work order was completed. Stream type `requisitions.WorkOrder` (the work order's own stream); `requisition_id` is in every payload.

- CloudEvents type: `tl.core.WorkOrder.Completed.v1`
- Ledger payload class: `WorkOrderCompletedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `at` | string | yes | UTC time the work was completed (valid time, ADR-0026). |
| `feed_policy` | string or null | no | The feed policy the handler fixed when it wrote the event; always "full". |
| `feed_text` | string or null | no | The line of the feed card. |
| `hours_actual` | string or null | no | Decimal text with one decimal, or null. |
| `requisition_id` | string | yes | The requisition. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "at": "2026-11-02T08:00:00Z",
      "feed_policy": "full",
      "feed_text": "Work order P123-WO-0001 completed",
      "hours_actual": "96.0",
      "requisition_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P1"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/WorkOrder.Completed/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.WorkOrder.Completed.v1"
}
```

## WorkOrder.Opened

A work order was opened by an approval. Stream type `requisitions.WorkOrder` (the work order's own stream); `requisition_id` is in every payload.

- CloudEvents type: `tl.core.WorkOrder.Opened.v1`
- Ledger payload class: `WorkOrderOpenedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `at` | string or null | no | UTC time the fact happened; null means the time it was recorded (valid time, ADR-0026). |
| `feed_policy` | string or null | no | The feed policy the handler fixed when it wrote the event; always "none" (no feed card). |
| `hours_planned` | string or null | no | Decimal text with one decimal, or null. |
| `requisition_id` | string | yes | The requisition. |
| `work_kind` | string | yes | erect, modify, dismantle, lift, general, labour or issue. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "at": "2026-11-02T08:00:00Z",
      "feed_policy": "none",
      "requisition_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P1",
      "work_kind": "labour"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/WorkOrder.Opened/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.WorkOrder.Opened.v1"
}
```

## WorkOrder.Scheduled

A work order was scheduled. Stream type `requisitions.WorkOrder` (the work order's own stream); `requisition_id` is in every payload.

- CloudEvents type: `tl.core.WorkOrder.Scheduled.v1`
- Ledger payload class: `WorkOrderScheduledPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `at` | string or null | no | UTC time the fact happened; null means the time it was recorded (valid time, ADR-0026). |
| `hours_planned` | string or null | no | Planned hours, text with one decimal from "0.0" to "10000000.0"; absent when the command gives none. |
| `planned_finish` | string or null | no | YYYY-MM-DD, not before the start. |
| `planned_start` | string | yes | YYYY-MM-DD. |
| `requisition_id` | string | yes | The requisition. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "at": "2026-11-02T08:00:00Z",
      "planned_finish": "2026-11-13",
      "planned_start": "2026-11-02",
      "requisition_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P1"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/WorkOrder.Scheduled/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.WorkOrder.Scheduled.v1"
}
```

## WorkOrder.Started

Work on a work order started. Stream type `requisitions.WorkOrder` (the work order's own stream); `requisition_id` is in every payload.

- CloudEvents type: `tl.core.WorkOrder.Started.v1`
- Ledger payload class: `WorkOrderStartedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `at` | string | yes | UTC time the work started (valid time, ADR-0026). |
| `requisition_id` | string | yes | The requisition. |

### Sample delivered event

```json
{
  "data": {
    "changes": {},
    "detail": {
      "at": "2026-11-02T08:00:00Z",
      "requisition_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P1"
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/WorkOrder.Started/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.WorkOrder.Started.v1"
}
```

## Workflow.Transitioned

A record moved from one workflow state to another.

- CloudEvents type: `tl.core.Workflow.Transitioned.v1`
- Ledger payload class: `WorkflowTransitionedPayload`
- Version: 1

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `conformance` | string or null | no | Conformance after the transition. |
| `effective_schema_hash` | string or null | no | Hash of the effective schema in force. |
| `from_state` | string | yes | State before. |
| `guards_evaluated` | any | no | List of {kind, passed, message} for each guard that ran. |
| `reason` | string or null | no | Free-text reason. |
| `signature` | any | no | Signature data when the transition was signed. |
| `to_state` | string | yes | State after. |
| `transition` | string | yes | Transition name. |
| `workflow` | string | yes | Workflow id. |
| `workflow_version` | integer or null | no | Workflow version. |

### Sample delivered event

```json
{
  "data": {
    "changes": {
      "status": [
        "InReview",
        "Issued"
      ]
    },
    "detail": {
      "conformance": "ok",
      "effective_schema_hash": "9f2c",
      "from_state": "InReview",
      "guards_evaluated": [
        {
          "kind": "required_pset",
          "message": "",
          "passed": true
        }
      ],
      "reason": null,
      "signature": null,
      "to_state": "Issued",
      "transition": "issue",
      "workflow": "document",
      "workflow_version": 1
    },
    "links": [],
    "origin": {
      "api": "https://tl.example.com/api/v1/p/P123/records/01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "id": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
      "key": "47-1234-W012",
      "type": "core.Record",
      "uri": "https://tl.example.com/c/acme/p/P123/r/core.Record/47-1234-W012@v7",
      "version": 7
    }
  },
  "datacontenttype": "application/json",
  "dataschema": "https://tl.example.com/schema/events/Workflow.Transitioned/1",
  "id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
  "source": "https://tl.example.com/c/acme/p/P123",
  "specversion": "1.0",
  "subject": "urn:tl:01J9Z6Q4W3X2Y1V0T9S8R7Q6P5",
  "time": "2026-10-09T03:14:07.000000Z",
  "tlactor": "user:jsmith",
  "tlcorrelationid": "01J9Z6Q4W3X2Y1V0T9S8R7Q6PX",
  "tlseq": 48211933,
  "tlstreamversion": 7,
  "type": "tl.core.Workflow.Transitioned.v1"
}
```
