"""Expected, user-correctable command failures (brief 5.1). Each takes a human-readable message."""

from typing import Any, Final


class ServiceError(Exception):
    """Base class for expected, user-correctable command failures."""


class RetryableTransactionError(ServiceError):
    """The database rolled the transaction back (deadlock, serialization failure, busy lock).

    Nothing was written; running the command again may succeed.
    """


class LockTimeoutError(RetryableTransactionError):
    """The write lock was not free in time; nothing was written, retry."""


class KeyRequiredError(ServiceError): ...  # CreateRecord without a key


#: The one text of a refused key on the create paths of ``records.py`` (R17). It names neither the
#: key nor the scope and says nothing of the holder: a hidden record, a voided one and a visible
#: one answer alike, so a refusal cannot be used to find a record the reader may not see.
KEY_NOT_AVAILABLE: Final = "key not available"


class DuplicateKeyError(ServiceError): ...  # (scope, key) already exists, voided or not


class ReservedKeyError(ServiceError): ...  # a typed-in key holds a character modules reserve


class ReservedLinkSourceError(ServiceError): ...  # a link source only the system may claim


class ReservedIdentifierError(ServiceError): ...  # a correlation id or source the system alone sets


class RoleClaimError(ServiceError): ...  # a client named workflow roles; the server derives them


class UnsupportedRecordTypeError(ServiceError): ...  # record_type other than "core.Record"


class RecordNotFoundError(ServiceError): ...  # stream_id unknown, or it belongs to another scope


class RecordVoidedError(ServiceError): ...  # update of a voided record


class AlreadyVoidedError(ServiceError): ...  # void of a voided record


class NoChangesError(ServiceError): ...  # update where nothing differs


class UnsupportedFieldError(ServiceError): ...  # update of a field outside title/description/psets


class UnknownPsetError(
    ServiceError
): ...  # pset (or record type) not in the scope's effective schema


class LayerError(
    ServiceError
): ...  # key or pset does not belong to the requested layer, or the layer is not writable


class PsetValidationError(ServiceError):
    """Values break a structural rule (type, unknown key, null). ``issues`` lists each one."""

    def __init__(self, message: str, issues: list[str] | None = None) -> None:
        super().__init__(message)
        self.issues: list[str] = issues if issues is not None else []


class InvalidScopeError(ServiceError): ...  # scope is neither "company" nor "project:<id>"


# --- links (P0-I3) -----------------------------------------------------------------------------


class LinkNotFoundError(ServiceError): ...  # link_id unknown, or it belongs to another scope


class InvalidLinkTransitionError(ServiceError): ...  # the link's status does not allow this event


class DuplicateLinkError(ServiceError): ...  # a live link with the same ends and relation exists


class SuggestionDeclinedError(ServiceError): ...  # a person declined this suggestion before


class UnknownRelationError(ServiceError): ...  # relation code not in the vocabulary (or an inverse)


class SelfLinkError(ServiceError): ...  # a record cannot be linked to itself


class CrossScopeLinkError(ServiceError): ...  # target is in another project (brief 3: company only)


# --- numbering (P0-I3) -------------------------------------------------------------------------


class NumberingError(ServiceError): ...  # base class for numbering failures


class NoNumberingPatternError(KeyRequiredError): ...  # key omitted and no pattern applies


class NumberingValueError(NumberingError): ...  # a pattern segment has no usable value


class GapFreeError(NumberingError): ...  # standalone allocation from a gap-free pattern


class NotAvailableError(NumberingError): ...  # a stubbed capability (reserved ranges)


# --- workflow (P0-I3) --------------------------------------------------------------------------


class NoWorkflowError(ServiceError): ...  # no workflow definition applies to the record


class UnknownTransitionError(ServiceError): ...  # transition name unknown, or not from this state


class InvalidStateError(ServiceError): ...  # the record's status is not a state of its workflow


class GuardFailedError(ServiceError):
    """One or more guards of a transition failed. ``results`` lists every guard, passed or not."""

    def __init__(self, message: str, results: list[Any] | None = None) -> None:
        super().__init__(message)
        self.results: list[Any] = results if results is not None else []


# --- files (P0-I4) -----------------------------------------------------------------------------


class FileError(ServiceError): ...  # base class for upload and file failures


class UnknownSlotError(FileError): ...  # the record type declares no such slot


class FileTypeNotAcceptedError(FileError): ...  # content type not in the slot's accepted types


class FileTooLargeError(FileError): ...  # size above the slot's (or the generic) limit


class SlotFullError(FileError): ...  # the record's slot already holds its ``max_count`` files


class UploadTokenError(FileError): ...  # upload id is malformed, forged, expired, or someone else's


class UploadIncompleteError(FileError): ...  # complete called before any bytes arrived


class UploadVerificationError(
    FileError
): ...  # received bytes differ from the declared size or hash


class ContentRejectedError(FileError): ...  # these bytes were rejected by a scan before


class UnknownFileError(FileError): ...  # file_id unknown, or it belongs to another scope


class FileQuarantinedError(FileError): ...  # unreadable by others until the scan passes


class FileRejectedError(FileError): ...  # the file was rejected and cannot be read


class InvalidFileTransitionError(FileError): ...  # the file's status does not allow this event


class ObjectMissingError(FileError): ...  # the ledger has the file but the store does not


# --- feed (P0-I6) ------------------------------------------------------------------------------


class PostNotFoundError(ServiceError): ...  # post_id unknown, or it belongs to another scope


class PostRetractedError(ServiceError): ...  # edit, retract or react on a retracted post


class ReactionsDisabledError(ServiceError): ...  # feed.reactions.enabled is off


class NotPostAuthorError(
    ServiceError
): ...  # edit or retract of a post by someone who did not write it


# --- proposals (P0-I6 workstream B) -------------------------------------------------------------


class ProposalNotFoundError(
    ServiceError
): ...  # proposal_id unknown, or it belongs to another scope


class ProposalNotPendingError(ServiceError): ...  # accept or reject of a proposal already decided


class InvalidProposalError(ServiceError): ...  # wrong tool for the command, bad summary or reason


class BudgetExceededError(ServiceError): ...  # the agent's proposals for the UTC day are used up


class QueueFullError(ServiceError): ...  # a review queue is at its cap (P2-X2); fixed text


class ProposalDeciderError(ServiceError): ...  # only a person (user:<id>) accepts or rejects


class ProposalAccessError(ServiceError): ...  # the accepting person lacks the access it needs


# --- settings (P0-I8 workstream A) -------------------------------------------------------------


class SettingError(ServiceError): ...  # base class for about:config failures


class UnknownSettingError(SettingError): ...  # no definition has this key


class InvalidSettingValueError(SettingError): ...  # the value is not of the key's type or range


class SettingScopeError(
    SettingError
): ...  # layer malformed, not allowed for the key, or a user key


class SettingLockedError(SettingError): ...  # the company locked the key for projects


class SettingOutOfBoundsError(SettingError): ...  # outside the bounds the company set for projects


class ReasonRequiredError(SettingError): ...  # an advanced or dangerous key needs a reason


class RiskNotAcceptedError(SettingError): ...  # a dangerous key needs "I accept the risk"


class SecretSettingUnavailableError(SettingError): ...  # secrets need a vault (a human gate)


class SettingNotLockableError(SettingError): ...  # the definition does not allow a lock or bounds


class SettingChangeNotFoundError(SettingError): ...  # no such change in the key's history


class SettingsDocumentError(SettingError): ...  # an import file that is not a settings document


class SettingRevertNotLatestError(SettingError): ...  # only the newest change of a layer is undone
