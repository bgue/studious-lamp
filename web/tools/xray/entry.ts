// Bundle entry for the `xray` CLI: tools/xray.mjs builds this (vite ssr, one ES module; web-ifc, three and three-mesh-bvh stay external) into
// tools/xray/xray.bundle.mjs when it is missing or older than the sources it reads. Same way as xray-replay.
export { opRegistry } from '../../src/ops/default';
export { registerBuiltinOps } from '../../src/ops/builtin';
export { listEntries } from '../../src/ops/registry';
export { createHeadlessContext } from '../../src/ops/headlessContext';
export { parseCli, coerceParams, exitFor, EXIT, CliArgError } from '../../src/ops/cliArgs';
export { privacyProblems } from '../../src/ledger/privacy';
export { parseJobs } from '../../src/issues/issueSubset';
export { runTaskHeadless } from '../../src/anim/script/taskHeadless';
export { readProblem } from '../../src/dispatch/read';
export { parseConfigText } from '../../src/config/io';
export { setTypeWords } from '../../src/issues/typeWords';
// pages that send back, and the office side (tools/xray/responses.mjs)
export { LIMITS, PICTURE_FORMAT, SIGNOFFS, releaseId } from '../../src/respond/format';
export { RespondError, enablePage, pageFacts, sendAddress } from '../../src/respond/enable';
export { Invalid, checkPicture, openMessage, picturesOf, readPicture, readResponse } from '../../src/respond/read';
export { TABLE_HEAD, bcfOf, csvRows, nextLine, readLines, tableRows, updatesOf } from '../../src/respond/office';
export { updateText } from '../../src/issues/updateWords';
export { phoneTestHtml } from '../../src/phonetest/html';
