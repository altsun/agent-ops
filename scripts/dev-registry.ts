import {digest} from '../services/api/src/index.js';
// Only emits explicitly synthetic, well-known local credentials. Never production secrets.
console.log(JSON.stringify([
  {hash:await digest('synthetic-upload-token'),device_id:'54fb2bfb-d99a-48f3-a2e9-77d3ae21c04c',
    scopes:['events:write','projects:register'],revoked:false},
  {hash:await digest('synthetic-report-token'),device_id:null,scopes:['reports:read'],revoked:false}
]));
