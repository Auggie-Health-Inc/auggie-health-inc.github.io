// Relative publication age for the bar ("Last pub 3 days ago"). Shared by the
// browser module and the server renderers so both print the same words.
const UNITS = [['year',31536000],['week',604800],['day',86400],['hour',3600],['minute',60],['second',1]];
export function ageLabel(iso, now=Date.now()){
  const then=Date.parse(iso);
  if(!Number.isFinite(then)||then>now)return 'Not published';
  const seconds=(now-then)/1000;
  for(const [unit,size] of UNITS)if(seconds>=size){
    const n=Math.floor(seconds/size);
    return `Last pub ${n} ${unit}${n===1?'':'s'} ago`;
  }
  return 'Last pub just now';
}
