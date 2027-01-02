import java.lang.reflect.Proxy;
import java.io.Serializable;
import org.apache.flink.util.InstantiationUtil;
import org.apache.flink.streaming.api.functions.source.SourceFunction;
class SourceCheck {
  static int count(Object source) throws Exception {
    int[] n = new int[2];
    Object lock = new Object();
    SourceFunction.SourceContext ctx = (SourceFunction.SourceContext)Proxy.newProxyInstance(
      SourceCheck.class.getClassLoader(), new Class[]{SourceFunction.SourceContext.class},(p,m,a)->{
        switch(m.getName()){
          case "getCheckpointLock":return lock;
          case "collectWithTimestamp":case "collect":n[0]++;break;
          case "emitWatermark":n[1]++;break;
        }
        return null;
      });
    ((SourceFunction)source).run(ctx);
    if(n[1]!=1) throw new AssertionError();
    return n[0];
  }
  public static void main(String[] args) throws Exception {
    for(String kind:new String[]{"Job","Task"}){
      Class<?> c=Class.forName("clusterdata.query.LongestSessionPerJob$"+kind+"EventSource");
      var constructor=c.getDeclaredConstructor(String.class);
      constructor.setAccessible(true);
      var field=c.getDeclaredField("running");
      field.setAccessible(true);
      Serializable obj=(Serializable)constructor.newInstance("/app/workspace/data/"+kind.toLowerCase()+"_events/part-00001-of-00500.csv.gz");
      Object clone=InstantiationUtil.clone(obj);
      int a=count(obj),b=count(clone);
      System.out.println(kind+" running="+field.getBoolean(obj)+" -> "+field.getBoolean(clone)+" records="+a+" -> "+b);
      if(!field.getBoolean(obj)||field.getBoolean(clone)||a==0||b!=0) throw new AssertionError();
    }
  }
}
