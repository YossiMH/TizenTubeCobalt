/**
 * Link exactly two method references on the signed v12 helper's genuine
 * scheduling path. Reject any other base, call-site inventory or added class.
 * The build driver independently checks a full before/after disassembly.
 */
import com.android.tools.smali.dexlib2.*;
import com.android.tools.smali.dexlib2.iface.*;
import com.android.tools.smali.dexlib2.iface.instruction.*;
import com.android.tools.smali.dexlib2.iface.instruction.formats.Instruction35c;
import com.android.tools.smali.dexlib2.iface.reference.MethodReference;
import com.android.tools.smali.dexlib2.immutable.ImmutableDexFile;
import com.android.tools.smali.dexlib2.immutable.instruction.ImmutableInstruction35c;
import com.android.tools.smali.dexlib2.immutable.reference.ImmutableMethodReference;
import com.android.tools.smali.dexlib2.rewriter.*;
import com.android.tools.smali.dexlib2.writer.pool.DexPool;

import java.io.File;
import java.util.ArrayList;
import java.util.List;

public final class LinkColdWake {
    private static final String PKG = "Ldev/yossi/morningsesame/";
    private static final String RECEIVER = PKG + "AlarmReceiver;";
    private static final String COLD = PKG + "ColdWakeDispatch;";
    private static final String BEGIN = PKG + "RunCoordinator;->begin(Landroid/content/Context;Ljava/lang/String;)Ljava/lang/String;";
    private static final String REQUEST = PKG + "StartupAuthenticationCoordinator;->request(Landroid/content/Context;Ljava/lang/String;Ljava/lang/Runnable;Ljava/lang/Runnable;)V";

    static final class Calls extends RewriterModule {
        @Override public Rewriter<Instruction> getInstructionRewriter(Rewriters rewriters) {
            return new InstructionRewriter(rewriters) {
                @Override public Instruction rewrite(Instruction i) {
                    if (i.getOpcode() == Opcode.INVOKE_STATIC && i instanceof Instruction35c) {
                        Instruction35c at = (Instruction35c)i;
                        MethodReference m = (MethodReference)at.getReference();
                        if (m.toString().equals(BEGIN) || m.toString().equals(REQUEST)) {
                            return new ImmutableInstruction35c(i.getOpcode(), at.getRegisterCount(),
                                at.getRegisterC(), at.getRegisterD(), at.getRegisterE(),
                                at.getRegisterF(), at.getRegisterG(),
                                new ImmutableMethodReference(COLD, m.getName(), m.getParameterTypes(), m.getReturnType()));
                        }
                    }
                    return i;
                }
            };
        }
    }

    public static void main(String[] args) throws Exception {
        Opcodes api = Opcodes.forApi(26);
        DexFile base = DexFileFactory.loadDexFile(new File(args[0]), api);
        DexFile addon = DexFileFactory.loadDexFile(new File(args[1]), api);
        if (base.getClasses().size() != 85 || addon.getClasses().size() != 1)
            throw new IllegalStateException("unexpected class inventory");
        ClassDef extra = addon.getClasses().iterator().next();
        if (!extra.getType().equals(COLD)) throw new IllegalStateException("wrong adapter");
        List<ClassDef> combined = new ArrayList<>();
        Rewriter<ClassDef> changed = new DexRewriter(new Calls()).getClassDefRewriter();
        int begins = 0, requests = 0;
        for (ClassDef cls : base.getClasses()) {
            if (cls.getType().equals(COLD)) throw new IllegalStateException("already linked");
            if (cls.getType().equals(RECEIVER)) {
                for (Method method : cls.getMethods()) {
                    if (method.getImplementation() == null) continue;
                    for (Instruction i : method.getImplementation().getInstructions()) {
                        if (!(i instanceof ReferenceInstruction)) continue;
                        String ref = ((ReferenceInstruction)i).getReference().toString();
                        if (!ref.equals(BEGIN) && !ref.equals(REQUEST)) continue;
                        if (!method.getName().equals("onReceive") || i.getOpcode() != Opcode.INVOKE_STATIC)
                            throw new IllegalStateException("unexpected caller");
                        if (ref.equals(BEGIN)) begins++;
                        else requests++;
                    }
                }
                cls = changed.rewrite(cls);
            }
            combined.add(cls);
        }
        if (begins != 1 || requests != 1) throw new IllegalStateException("unexpected call counts");
        combined.add(extra);
        DexPool.writeTo(args[2], new ImmutableDexFile(api, combined));
    }
}
