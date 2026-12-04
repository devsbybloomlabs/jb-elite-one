// Sign-in with the MFA step (same accounts and rules as the web app). Demo buttons only when the API allows them.
import { Redirect } from "expo-router";
import { ComponentRef, useEffect, useRef, useState } from "react";
import { Image, KeyboardAvoidingView, Platform, ScrollView, TextInput, View } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { Banner, Button, Field, H1, P } from "@/components/ui";
import { get } from "@/lib/api";
import { Conflict, useAuth } from "@/lib/auth";
import { colors, space } from "@/lib/theme";

type Demo = { id: string; name: string; role: string };

export default function Login() {
  const { user, expired, signIn, verifyMfa, demoSignIn, confirmSwitch, cancelSwitch } = useAuth();
  const [email, setEmail] = useState(expired?.email ?? "");
  const [password, setPassword] = useState("");
  const [code, setCode] = useState("");
  const [mfa, setMfa] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [demos, setDemos] = useState<Demo[]>([]);
  const [conflict, setConflict] = useState<Conflict | null>(null);
  const passwordRef = useRef<ComponentRef<typeof TextInput>>(null);

  useEffect(() => {
    get<{ items?: Demo[] } | Demo[]>("/auth/demo-users")
      .then((d) => setDemos((Array.isArray(d) ? d : d.items || [])))
      .catch(() => setDemos([]));
  }, []);

  if (user) return <Redirect href="/" />;

  const run = async (fn: () => Promise<any>) => {
    setBusy(true); setError(null); setConflict(null);
    const r = await fn();
    setBusy(false);
    if ("mfa" in r) setMfa(r.mfa);
    else if ("error" in r) setError(r.error);
    else if ("conflict" in r) setConflict(r.conflict);
  };
  const submitPassword = () => { if (email && password && !busy) void run(() => signIn(email.trim(), password)); };
  const submitCode = () => { if (mfa && code.length === 6 && !busy) void run(() => verifyMfa(mfa, code)); };
  const changes = (n: number) => `${n} saved ${n === 1 ? "change" : "changes"}`;

  return (
    <SafeAreaView style={{ flex: 1, backgroundColor: colors.bg }}>
      <KeyboardAvoidingView behavior={Platform.OS === "ios" ? "padding" : undefined} style={{ flex: 1 }}>
        <ScrollView contentContainerStyle={{ padding: space(6), gap: space(4), flexGrow: 1, justifyContent: "center" }} keyboardShouldPersistTaps="handled">
          <View style={{ alignItems: "center", gap: space(3) }}>
            <View style={{ backgroundColor: colors.white, borderRadius: 16, padding: space(2) }}>
              <Image source={require("../../assets/jb-logo.png")} style={{ width: 72, height: 72 }} accessibilityLabel="JB Elite" />
            </View>
            <H1>JB Elite One</H1>
            <P muted>Field app for visits, jobs, approvals and expenses</P>
          </View>
          {expired && expired.unsent > 0 && !conflict ? (
            <Banner tone="warn">{`Your session ended. Sign in again${expired.name ? ` as ${expired.name}` : ""} to send ${changes(expired.unsent)}.`}</Banner>
          ) : null}
          {expired && expired.unsent === 0 && !conflict ? <Banner tone="info">Your session ended. Sign in again.</Banner> : null}
          {error ? <Banner tone="error">{error}</Banner> : null}
          {conflict ? (
            <View style={{ gap: space(2) }}>
              <Banner tone="warn">{`This phone has ${changes(conflict.count)} from ${conflict.name} that ${conflict.count === 1 ? "was" : "were"} not sent. Signing in as someone else discards them. To keep them, ${conflict.name === "another user" ? "the person who made them" : conflict.name} must sign in first.`}</Banner>
              <Button title={`Discard ${conflict.count} and sign in`} variant="danger" busy={busy}
                label={`Discard ${conflict.count} unsent changes and sign in`}
                onPress={() => run(async () => confirmSwitch())} />
              <Button title="Cancel" variant="ghost" label="Cancel sign-in" onPress={() => { cancelSwitch(); setConflict(null); }} />
            </View>
          ) : null}
          {conflict ? null : !mfa ? (
            <>
              <Field label="Work email" value={email} onChangeText={setEmail} autoCapitalize="none" autoComplete="email"
                keyboardType="email-address" textContentType="username" returnKeyType="next"
                onSubmitEditing={() => (password ? submitPassword() : passwordRef.current?.focus())} />
              <Field ref={passwordRef} label="Password" value={password} onChangeText={setPassword} secureTextEntry autoComplete="password"
                textContentType="password" returnKeyType="go" onSubmitEditing={submitPassword} />
              <Button title="Sign in" busy={busy} disabled={!email || !password} onPress={submitPassword} />
            </>
          ) : (
            <>
              <P>Enter the 6-digit code from your authenticator app.</P>
              <Field label="Authentication code" value={code} onChangeText={setCode} keyboardType="number-pad" maxLength={6}
                autoComplete="one-time-code" textContentType="oneTimeCode" returnKeyType="go" onSubmitEditing={submitCode} />
              <Button title="Verify" busy={busy} disabled={code.length !== 6} onPress={submitCode} />
              <Button title="Back" variant="ghost" onPress={() => { setMfa(null); setCode(""); }} />
            </>
          )}
          {demos.length > 0 && !mfa && !conflict ? (
            <View style={{ gap: space(2), marginTop: space(4) }}>
              <P muted>Demo accounts</P>
              {demos.map((d) => (
                <Button key={d.id} variant="ghost" title={`${d.name} (${d.role})`} label={`Demo sign in as ${d.name}`}
                  onPress={() => run(() => demoSignIn(d.id))} />
              ))}
            </View>
          ) : null}
        </ScrollView>
      </KeyboardAvoidingView>
    </SafeAreaView>
  );
}
