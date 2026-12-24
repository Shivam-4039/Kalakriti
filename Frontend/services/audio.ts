import { Audio } from 'expo-av';

let currentRecording: Audio.Recording | null = null;
let currentSound: Audio.Sound | null = null;

// Request microphone permissions
export const requestAudioPermissions = async (): Promise<boolean> => {
  try {
    const { status } = await Audio.requestPermissionsAsync();
    return status === 'granted';
  } catch (error) {
    console.error('[AudioService] Failed to request permissions:', error);
    return false;
  }
};

// Start recording audio in a format the backend can normalize.
export const startRecording = async (): Promise<void> => {
  const hasPermission = await requestAudioPermissions();
  if (!hasPermission) {
    throw new Error('Microphone permission not granted.');
  }

  await Audio.setAudioModeAsync({
    allowsRecordingIOS: true,
    playsInSilentModeIOS: true,
    shouldDuckAndroid: true,
    playThroughEarpieceAndroid: false,
  });

  if (currentRecording) {
    await stopRecording();
  }

  const recording = new Audio.Recording();
  const recordingOptions: Audio.RecordingOptions = {
    android: {
      extension: '.m4a',
      outputFormat: Audio.AndroidOutputFormat.MPEG_4,
      audioEncoder: Audio.AndroidAudioEncoder.AAC,
      sampleRate: 16000,
      numberOfChannels: 1,
      bitRate: 128000,
    },
    ios: {
      extension: '.m4a',
      outputFormat: Audio.IOSOutputFormat.MPEG4AAC,
      audioQuality: Audio.IOSAudioQuality.HIGH,
      sampleRate: 16000,
      numberOfChannels: 1,
      bitRate: 128000,
      linearPCMBitDepth: 16,
      linearPCMIsBigEndian: false,
      linearPCMIsFloat: false,
    },
    web: {
      mimeType: 'audio/webm',
      bitsPerSecond: 128000,
    },
  };

  await recording.prepareToRecordAsync(recordingOptions);
  try {
    await recording.startAsync();
    currentRecording = recording;
  } catch (error) {
    try {
      await recording.stopAndUnloadAsync();
    } catch (cleanupError) {
      console.error('[AudioService] Failed to clean up recording:', cleanupError);
    }
    throw error;
  }
};

// Stop recording and return local URI of recorded WAV file
export const stopRecording = async (): Promise<string | null> => {
  const recording = currentRecording;
  currentRecording = null;
  if (!recording) return null;
  try {
    await recording.stopAndUnloadAsync();
    return recording.getURI();
  } catch (error) {
    console.error('[AudioService] Failed to stop recording:', error);
    return null;
  } finally {
    try {
      await Audio.setAudioModeAsync({
        allowsRecordingIOS: false,
        playsInSilentModeIOS: true,
      });
    } catch (error) {
      console.error('[AudioService] Failed to restore audio mode:', error);
    }
  }
};

// Play base64 encoded audio string returned from API TTS
export const playBase64Audio = async (
  base64String: string,
  onPlaybackFinished?: () => void,
  contentType = 'audio/wav'
): Promise<boolean> => {
  try {
    await stopAudioPlayback();

    // Standardize data URI format
    const audioUri = base64String.startsWith('data:audio')
      ? base64String
      : `data:${contentType};base64,${base64String}`;

    const { sound } = await Audio.Sound.createAsync(
      { uri: audioUri },
      { shouldPlay: true }
    );

    currentSound = sound;

    sound.setOnPlaybackStatusUpdate((status) => {
      if (status.isLoaded && status.didJustFinish) {
        sound.unloadAsync().catch(() => {});
        if (currentSound === sound) currentSound = null;
        if (onPlaybackFinished) onPlaybackFinished();
      } else if (!status.isLoaded && status.error) {
        console.error('[AudioService] Playback status error:', status.error);
        if (currentSound === sound) currentSound = null;
        if (onPlaybackFinished) onPlaybackFinished();
      }
    });

    return true;
  } catch (error) {
    console.error('[AudioService] Failed to play base64 audio:', error);
    return false;
  }
};

// Stop any currently playing audio
export const stopAudioPlayback = async (): Promise<void> => {
  const sound = currentSound;
  currentSound = null;
  if (!sound) return;
  try {
    await sound.stopAsync();
    await sound.unloadAsync();
  } catch (error) {
    console.error('[AudioService] Failed to stop audio playback:', error);
  }
};