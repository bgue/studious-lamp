"""The HTTP client WS-D wraps as the remote ``ClientInterface`` (brief 4).

``ApiClient(base_url, token)`` offers the ``ClientInterface`` methods with the same names,
parameters and return types, plus ``query_records``/``count_records`` (O3), the file calls, the
event feed, the about:config settings calls and the account calls (`tl_api.client.auth.sign_in`
and the admin module).
See ``tl_api.client.base`` for how errors map back to exceptions.
"""

from tl_api.client.activity import ActivityApi
from tl_api.client.admin import AdminApi
from tl_api.client.agent_stop import AgentStopApi
from tl_api.client.auth import AuthApi
from tl_api.client.awp import AwpApi
from tl_api.client.awp_weeks import AwpWeeksApi
from tl_api.client.base import ApiClientBase
from tl_api.client.correspondence import CorrespondenceApi
from tl_api.client.cost import CostApi
from tl_api.client.derivation import DerivationApi
from tl_api.client.documents import DocumentsApi
from tl_api.client.engineering import EngineeringApi
from tl_api.client.events import EventsApi
from tl_api.client.feed import FeedApi
from tl_api.client.files import FilesApi
from tl_api.client.forms import FormsApi
from tl_api.client.insights import InsightsApi
from tl_api.client.integration import IntegrationApi
from tl_api.client.iwp import IwpApi
from tl_api.client.links import LinksApi
from tl_api.client.materials import MaterialsApi
from tl_api.client.permits import PermitsApi
from tl_api.client.proposals import ProposalsApi
from tl_api.client.quality import QualityApi
from tl_api.client.records import RecordsApi
from tl_api.client.registers import RegistersApi
from tl_api.client.requisitions import RequisitionsApi
from tl_api.client.scaffold import ScaffoldApi
from tl_api.client.schedule import ScheduleApi
from tl_api.client.schemareg import SchemaRegistryApi
from tl_api.client.settings import SettingsApi
from tl_api.client.threads import ThreadsApi
from tl_api.client.types_api import TypesApi


class ApiClient(
    RecordsApi,
    ActivityApi,
    LinksApi,
    FilesApi,
    EventsApi,
    FeedApi,
    ProposalsApi,
    SettingsApi,
    TypesApi,
    EngineeringApi,
    DocumentsApi,
    CorrespondenceApi,
    DerivationApi,
    ScheduleApi,
    AwpApi,
    AwpWeeksApi,
    CostApi,
    MaterialsApi,
    QualityApi,
    ScaffoldApi,
    RegistersApi,
    PermitsApi,
    FormsApi,
    SchemaRegistryApi,
    AuthApi,
    AdminApi,
    AgentStopApi,
    IntegrationApi,
    IwpApi,
    RequisitionsApi,
    ThreadsApi,
    InsightsApi,
):
    """One connection, every group of methods."""


__all__ = ["ApiClient", "ApiClientBase"]
