# NEXUS AI iOS beta client

Native SwiftUI starter app (iOS 17+). Connects to the existing protected Render API using a workspace bearer token held in memory. Lists already indexed snapshots, displays review quota, requests a local analysis and records approval/rejection.

On a Mac with Xcode and XcodeGen installed, run `xcodegen generate` in this directory, open NexusAI.xcodeproj, and build the NexusAI scheme for a simulator. No signing or App Store distribution has been configured. The build and simulator flow must be independently verified before treating this as a released mobile app. Do not share your real workspace token or store it in source control.
