import { registerRootComponent } from 'expo';
import { useEffect, useRef, useState } from 'react';
import { AppState, Linking, Pressable, StatusBar, StyleSheet, Text, View } from 'react-native';
import { WebView } from 'react-native-webview';

// PrintOS on the phone: the page your own Mac serves over Tailscale, without a browser around it. tools/phone.sh fills in the address.
const address = process.env.EXPO_PUBLIC_PRINTOS || '';

function App() {
  const web = useRef(null), [gone, setGone] = useState(!address);
  useEffect(() => { // while the phone was away, parts may have changed
    const s = AppState.addEventListener('change', (now) => { if (now === 'active') web.current?.injectJavaScript('window.onfocus && window.onfocus();true'); });
    return () => s.remove();
  }, []);
  return (
    <View style={look.all}>
      <StatusBar barStyle="light-content" />
      {gone ? (
        <View style={look.gone}>
          <Text style={look.title}>Your Mac does not answer</Text>
          <Text style={look.text}>Open PrintOS on the Mac, turn on "On your phone" there, and check that Tailscale is on here.</Text>
          {!!address && <Pressable style={look.button} onPress={() => setGone(false)}><Text style={look.word}>Try again</Text></Pressable>}
        </View>
      ) : (
        <WebView ref={web} source={{ uri: address }} style={look.all} contentInsetAdjustmentBehavior="never" automaticallyAdjustContentInsets={false} bounces={false}
          hideKeyboardAccessoryView allowsLinkPreview={false} onError={() => setGone(true)} onHttpError={(e) => { if (e.nativeEvent.statusCode >= 500) setGone(true); }}
          onContentProcessDidTerminate={() => web.current?.reload()}
          onShouldStartLoadWithRequest={({ url }) => { if (url.startsWith(address) || url === 'about:blank') return true; Linking.openURL(url); return false; }} />
      )}
    </View>
  );
}
const look = StyleSheet.create({
  all: { flex: 1, backgroundColor: '#2b6152' },
  gone: { flex: 1, justifyContent: 'center', padding: 32, gap: 14 },
  title: { color: '#fff', fontSize: 30, fontFamily: 'DIN Alternate' },
  text: { color: '#dfeae4', fontSize: 17, lineHeight: 24 },
  button: { alignSelf: 'flex-start', backgroundColor: '#fff', borderRadius: 8, paddingHorizontal: 18, minHeight: 48, justifyContent: 'center' },
  word: { color: '#14302a', fontSize: 17, fontWeight: '600' },
});
registerRootComponent(App);
