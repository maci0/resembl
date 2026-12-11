; ---- 10012440 ----
?_2085:
    mov eax, dword [esp+10H]
    mov ecx, dword [esp+0CH]
    mov edx, dword [esp+8H]
    push eax
    mov eax, dword [esp+8H]
    push ecx
    push edx
    push eax
    call ?_0916
    xor ecx, ecx
    add esp, 16
    cmp ecx, eax
    sbb eax, eax
    neg eax
    ret
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
?_2086: push ecx
    push ebx
    push ebp
    push esi
    push edi
    push ?_5342
    push 57600
    call ?_0640
    mov esi, dword [esp+20H]
    mov edi, dword [esp+24H]
    push esi
    push 1
    mov ebx, eax
    push 4
    push edi
    mov dword [esp+28H], ebx
    call ?_2085
    add esp, 24
    test eax, eax
    jnz ?_2087
    pop edi
    pop esi
    pop ebp
    pop ebx
    pop ecx
    ret
