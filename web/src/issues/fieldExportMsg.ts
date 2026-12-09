// The sentence for a failure of the issue choice: the message of a SubsetError, or a generic line.
export const subsetTopicsMessage = (e: unknown): string => (e instanceof Error && e.message ? e.message : 'These issues could not be chosen.');
