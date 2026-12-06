declare module "@opencode/plugin" {
    export interface HookFilter {
        providerID?: string;
    }

    export interface HttpRequestEvent {
        model: { id: string };
    }

    export interface RetryEvent {
        error: unknown;
        attempt: number;
        decision?: unknown;
    }

    export interface GenerationEvent {
        options: {
            maxTokens?: number;
            [key: string]: unknown;
        };
    }

    export type GenerationHookKind = "context" | "compaction" | "generate" | "title";

    export interface PluginSession {
        hook(
            name: "http.request",
            handler: (event: HttpRequestEvent) => void | Promise<void>,
            filter?: HookFilter,
        ): Promise<void>;
        hook(
            name: "retry",
            handler: (event: RetryEvent) => void | Promise<void>,
            filter?: HookFilter,
        ): Promise<void>;
        hook(
            name: GenerationHookKind,
            handler: (event: GenerationEvent) => void | Promise<void>,
            filter?: HookFilter,
        ): Promise<void>;
    }

    export interface PluginContext {
        location: {
            directory: string;
            project?: { canonical?: string };
        };
        session: PluginSession;
    }

    export interface PluginConfig {
        id: string;
        setup(ctx: PluginContext): void | Promise<void>;
    }

    export const Plugin: {
        define(config: PluginConfig): PluginConfig;
    };
}