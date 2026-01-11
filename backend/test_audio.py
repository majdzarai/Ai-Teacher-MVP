"""
Test script to debug audio publishing to LiveKit.
Run this to verify AudioFrame creation and audio publishing works.
"""
import asyncio
import numpy as np
from livekit import rtc, api
from config.settings import get_settings

settings = get_settings()

async def test_audio_frame():
    """Test AudioFrame creation."""
    print("Testing AudioFrame creation...")

    # Generate a simple sine wave tone (440Hz = A4 note)
    sample_rate = 16000
    duration_sec = 2
    frequency = 440

    t = np.linspace(0, duration_sec, int(sample_rate * duration_sec), dtype=np.float32)
    audio_float = 0.3 * np.sin(2 * np.pi * frequency * t)  # 30% volume
    audio_int16 = (audio_float * 32767).astype(np.int16)
    audio_bytes = audio_int16.tobytes()

    print(f"Generated {len(audio_bytes)} bytes of test audio ({duration_sec}s)")

    # Save test tone to file
    import wave
    with wave.open("test_tone.wav", 'wb') as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(sample_rate)
        wav.writeframes(audio_bytes)
    print("Saved test tone to test_tone.wav - play this to verify audio generation works")

    # Test AudioFrame creation methods
    print("\n--- Testing AudioFrame.create() method ---")
    try:
        samples = len(audio_int16)
        frame = rtc.AudioFrame.create(sample_rate, 1, samples)
        print(f"AudioFrame.create() SUCCESS: {type(frame)}")
        print(f"  frame.data type: {type(frame.data)}")
        print(f"  frame.data length: {len(frame.data)}")
        print(f"  frame.sample_rate: {frame.sample_rate}")
        print(f"  frame.num_channels: {frame.num_channels}")
        print(f"  frame.samples_per_channel: {frame.samples_per_channel}")

        # Try to copy data
        frame_array = np.frombuffer(frame.data, dtype=np.int16)
        print(f"  frame_array length: {len(frame_array)}")
        if len(frame_array) == len(audio_int16):
            np.copyto(frame_array, audio_int16)
            print("  Data copy SUCCESS")
        else:
            print(f"  Data copy FAILED - size mismatch: {len(frame_array)} vs {len(audio_int16)}")
    except Exception as e:
        print(f"AudioFrame.create() FAILED: {e}")

    print("\n--- Testing AudioFrame() constructor ---")
    try:
        frame2 = rtc.AudioFrame(
            data=audio_bytes,
            sample_rate=sample_rate,
            num_channels=1,
            samples_per_channel=len(audio_int16)
        )
        print(f"AudioFrame() constructor SUCCESS: {type(frame2)}")
    except Exception as e:
        print(f"AudioFrame() constructor FAILED: {e}")

    print("\n--- Connecting to LiveKit and publishing test audio ---")
    try:
        room = rtc.Room()

        # Generate token
        token = api.AccessToken(
            settings.livekit.api_key,
            settings.livekit.api_secret
        )
        token.with_identity("audio-test-bot")
        token.with_name("Audio Test Bot")
        token.with_grants(api.VideoGrants(
            room_join=True,
            room="audio-test-room",
            can_publish=True,
            can_subscribe=True,
        ))

        print(f"Connecting to {settings.livekit.url}...")
        await room.connect(settings.livekit.url, token.to_jwt())
        print(f"Connected to room: {room.name}")

        # Create audio source
        audio_source = rtc.AudioSource(sample_rate=sample_rate, num_channels=1)

        # Create and publish track
        track = rtc.LocalAudioTrack.create_audio_track("test-audio", audio_source)
        options = rtc.TrackPublishOptions(source=rtc.TrackSource.SOURCE_MICROPHONE)
        publication = await room.local_participant.publish_track(track, options)
        print(f"Published audio track: {publication.sid}")

        # Publish audio in chunks
        chunk_samples = 480  # 30ms at 16kHz
        chunk_bytes = chunk_samples * 2  # 2 bytes per sample

        print(f"\n*** JOIN THE ROOM NOW! ***")
        print(f"1. Go to: https://meet.livekit.io")
        print(f"2. Server URL: {settings.livekit.url}")
        print(f"3. Room: audio-test-room")
        print(f"\nWaiting for you to join (checking for participants)...")

        # Wait for a participant to join
        max_wait = 60  # 60 seconds
        waited = 0
        while waited < max_wait:
            participant_count = len(room.remote_participants)
            if participant_count > 0:
                print(f"\n✓ Participant detected! Found {participant_count} participant(s)")
                break
            await asyncio.sleep(1)
            waited += 1
            if waited % 10 == 0:
                print(f"  Still waiting... ({waited}s)")

        if len(room.remote_participants) == 0:
            print("\n✗ No participants joined after 60 seconds. Continuing anyway...")

        print(f"\n*** PLAYING TEST TONE (repeating for 30 seconds) ***")
        print("You should hear a 440Hz beep tone.")
        print("If you don't hear it, check if the 'Audio Test Bot' audio is muted in the UI.\n")

        # Play the tone multiple times for 30 seconds total
        total_play_time = 30  # seconds
        loops = total_play_time // duration_sec

        for loop in range(loops):
            print(f"Playing loop {loop + 1}/{loops}...")
            for i in range(0, len(audio_bytes), chunk_bytes):
                chunk = audio_bytes[i:i+chunk_bytes]
                if len(chunk) < chunk_bytes:
                    chunk = chunk + b'\x00' * (chunk_bytes - len(chunk))

                samples = len(chunk) // 2

                frame = rtc.AudioFrame.create(sample_rate, 1, samples)
                frame_array = np.frombuffer(frame.data, dtype=np.int16)
                chunk_array = np.frombuffer(chunk, dtype=np.int16)
                np.copyto(frame_array, chunk_array)

                await audio_source.capture_frame(frame)
                await asyncio.sleep(chunk_samples / sample_rate)

            await asyncio.sleep(0.5)  # Brief pause between loops

        print("\n*** AUDIO TEST COMPLETE ***")
        print("Did you hear the tone? (y/n)")

        await asyncio.sleep(1)
        await room.disconnect()
        print("Disconnected from room")

    except Exception as e:
        print(f"LiveKit test FAILED: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    asyncio.run(test_audio_frame())
