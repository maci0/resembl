; ---- 1001B0C0 ----
?_3235:
    push ebx
    xor ebx, ebx
    cmp dword [?_5589], ebx
    jnz ?_3236
    mov eax, dword [esp+8H]
    cmp eax, 97
    jl ?_3240
    cmp eax, 122
    jg ?_3240
    sub eax, 32
    pop ebx
    ret
?_3236: push esi
    mov esi, ?_5799
    push edi
    push esi
    call near [imp_InterlockedIncrement]
    cmp dword [?_5798], ebx
    mov edi, dword [imp_InterlockedDecrement]
    jz ?_3237
    push esi
    call edi
    push 19
    call ?_3610
    pop ecx
    push 1
    pop ebx
?_3237: push dword [esp+10H]
    call ?_3241
    test ebx, ebx
    pop ecx
    mov dword [esp+10H], eax
    jz ?_3238
    push 19
    call ?_3615
    pop ecx
    jmp ?_3239
?_3238: push esi
    call edi
?_3239: mov eax, dword [esp+10H]
    pop edi
    pop esi
?_3240: pop ebx
    ret
