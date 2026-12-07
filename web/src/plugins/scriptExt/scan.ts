// Host side of the scan script extension: tells it whether a point cloud is open (src/plugins/pointcloud.ts).
import { setScanPort } from '../../anim/script/ext/scan/port';
import { getPointCloud } from '../../ops/featureApis';

setScanPort({ hasCloud: () => getPointCloud()?.stats.loaded === true });
