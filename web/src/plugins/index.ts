// Plugin registry. Each plugin lives in its own module under src/plugins and is
// registered here. Order matters: install/onModel/onFrame hooks run in this order.
import type { AppPlugin } from '../app';
import { classStylesPlugin } from './classStyles';
import { sidebarPlugin } from './sidebar';
import { cinematicPlugin } from './cinematic';
import { oitPlugin } from './oit';
import { fileLoaderPlugin } from './fileLoader';
import { modelSetPlugin } from './modelSet';
import { viewModesPlugin } from './viewModes';
import { seeThroughPlugin } from './seeThrough';
import { imagingPlugin } from './imaging';
import { sectionPlugin } from './section';
import { gizmoPlugin } from './gizmo';
import { pointerModePlugin } from './pointerMode';
import { undoPlugin } from './undo';
import { cleanupPlugin } from './cleanup';
import { classifyPlugin } from './classify';
import { revisionPlugin } from './revision';
import { ifcSavePlugin } from './ifcSave';
import { hoverInfoPlugin } from './hoverInfo';
import { fullPropsPlugin } from './fullProps';
import { sourceTreePlugin } from './sourceTree';
import { presetsPlugin } from './presets';
import { keymapPlugin } from './keymap';
import { walkPlugin } from './walk';
import { addModePlugin } from './addMode';
import { toolbarPlugin } from './toolbar';
import { penetrationsPlugin } from './penetrations';
import { measurePlugin } from './measure';
import { bcfPlugin } from './bcf';
import { markupPlugin } from './markup';
import { pointcloudPlugin } from './pointcloud';
import { xrPlugin } from './xr';
import { bootPlugin } from './boot';
import { helpPlugin } from './help';
import { rightSidebarPlugin } from './rightSidebar';
import { exportParamsPlugin } from './exportParams';
import { configurationPlugin } from './configuration';
import { viewsPlugin } from './views';
import { flythroughPlugin } from './flythrough';
import { recordPlugin } from './record';
import { issuesPlugin } from './issues';
import { issueToolsPlugin } from './issueTools';
import { sheetsPlugin } from './sheets';
import { workPlugin } from './work';
import { fieldIssuesPlugin } from './fieldIssues';
import { partitionsPlugin } from './partitions';
import { bcfProjectPlugin } from './bcfProject';
import { topBarPlugin } from './topBar';
import { exportMenuPlugin } from './exportMenu';
import { awesomeBarPlugin } from './awesomeBar';
import { mapPlugin } from './map';
import { animScriptPlugin } from './animScript';
import { map4dPlugin } from './map4d';
import { whatsNewPlugin } from './whatsNew';
import { ledgerPlugin } from './ledger';
import { identityPlugin } from './identity';
import { concretePlugin } from './concrete';
import { agentPlugin } from './agent';
import { photosPlugin } from './photos';
import { selectionHintPlugin } from './selectionHint';

// agent before help (its chip controls carry help keys) and after flythrough (the score player it runs scripts on); it loads only on a page with the xray-agent meta.
// animScript before help (its tab controls carry help keys) and anywhere before rightSidebar: tabs added early are queued.
// fieldIssues right after work: it joins the Issues controller (filter bar, pins layer) and the Sets view, so it follows issues and sidebar.
// photos right after fieldIssues: it joins the Issues controller, the BCF controller and the toolbar they made.
// work (the saved sketches and issues of each model) right after sheets: it waits for the sheets store and joins the controllers.
// sheets right after issues (it adds the Sheets segment to the Issues panel and joins its controller).
// issues after views (its sidebar tab follows Views) and after bcf and markup (it joins their controllers).
// record right after flythrough (it drives the fly-through's player for the video export).
// flythrough right after views: it adds a section to the Views tab and registers the score player.
// configuration right after exportParams (its folder follows Export / import; it binds the viewer section and reads the params).
// views after exportParams (its factory snapshot is the state after the first model and any #p= link) and before boot.
// walk right after keymap: it adds `navigation style` to the Keyboard folder that the keymap plugin builds.
// pointerMode before gizmo (its toggle lives there); undo last: its onModel runs after boot has applied the link, preset and camera,
// so what boot changed is the starting state, not history.
// ledger right after revision: it hooks the classify service and the review manager, and reads the params of exportParams when it polls.
// revision right after classify: it reads the classify service and its onModel runs after the classifier took the new model.
// map4d (the 4D tab) before help and rightSidebar: its tab controls carry help keys; it reads the classifier, so it follows classify.
// whatsNew after boot (its card is for the normal viewer: it checks window.__xrayBoot itself) and before undo.
// help runs after every panel-building plugin so it can see all controls; rightSidebar last so it wraps the finished panel.
// topBar first: it creates the bar and the #xray-topbar-search host that the awesomeBar plugin mounts into, and its onModel
// takes the factory settings hash before any other plugin changes the state.
export const PLUGINS: AppPlugin[] = [topBarPlugin, fileLoaderPlugin, classStylesPlugin, sidebarPlugin, modelSetPlugin, cinematicPlugin, oitPlugin, viewModesPlugin, seeThroughPlugin, imagingPlugin, mapPlugin, sectionPlugin, pointerModePlugin, gizmoPlugin, cleanupPlugin, classifyPlugin, ifcSavePlugin, revisionPlugin, identityPlugin, concretePlugin, ledgerPlugin, hoverInfoPlugin, fullPropsPlugin, sourceTreePlugin, presetsPlugin, penetrationsPlugin, measurePlugin, bcfPlugin, markupPlugin, pointcloudPlugin, xrPlugin, toolbarPlugin, keymapPlugin, walkPlugin, addModePlugin, exportParamsPlugin, configurationPlugin, viewsPlugin, exportMenuPlugin, flythroughPlugin, recordPlugin, issuesPlugin, issueToolsPlugin, sheetsPlugin, workPlugin, partitionsPlugin, fieldIssuesPlugin, photosPlugin, bcfProjectPlugin, animScriptPlugin, map4dPlugin, agentPlugin, helpPlugin, rightSidebarPlugin, awesomeBarPlugin, bootPlugin, whatsNewPlugin, selectionHintPlugin, undoPlugin];
