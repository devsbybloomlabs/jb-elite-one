// Sign-in with the MFA step (same accounts and rules as the web app). Demo buttons only when the API allows them.
import { Redirect } from "expo-router";
import { useEffect, useState } from "react";
import { Image, KeyboardAvoidingView, Platform, ScrollView, View } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { Banner, Button, Field, H1, P } from "@/components/ui";
import { get } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { colors, space } from "@/lib/theme";

type Demo = { id: string; name: string; role: string };

export default function Login() {
  const { user, signIn, verifyMfa, demoSignIn } = useAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [code, setCode] = useState("");
  const [mfa, setMfa] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [demos, setDemos] = useState<Demo[]>([]);

  useEffect(() => {
    get<{ items?: Demo[] } | Demo[]>("/auth/demo-users")
      .then((d) => setDemos((Array.isArray(d) ? d : d.items || [])))
      .catch(() => setDemos([]));
  }, []);

  if (user) return <Redirect href="/" />;

  const run = async (fn: () => Promise<any>) => {
    setBusy(true); setError(null);
    const r = await fn();
    setBusy(false);
    if ("mfa" in r) setMfa(r.mfa);
    else if ("error" in r) setError(r.error);
  };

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
          {error ? <Banner tone="error">{error}</Banner> : null}
          {!mfa ? (
            <>
              <Field label="Work email" value={email} onChangeText={setEmail} autoCapitalize="none" autoComplete="email"
                keyboardType="email-address" textContentType="username" />
              <Field label="Password" value={password} onChangeText={setPassword} secureTextEntry autoComplete="password" textContentType="password" />
              <Button title="Sign in" busy={busy} disabled={!email || !password} onPress={() => run(() => signIn(email.trim(), password))} />
            </>
          ) : (
            <>
              <P>Enter the 6-digit code from your authenticator app.</P>
              <Field label="Authentication code" value={code} onChangeText={setCode} keyboardType="number-pad" maxLength={6}
                autoComplete="one-time-code" textContentType="oneTimeCode" />
              <Button title="Verify" busy={busy} disabled={code.length !== 6} onPress={() => run(() => verifyMfa(mfa, code))} />
              <Button title="Back" variant="ghost" onPress={() => { setMfa(null); setCode(""); }} />
            </>
          )}
          {demos.length > 0 && !mfa ? (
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
