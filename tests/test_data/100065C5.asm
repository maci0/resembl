; ---- 100065C5 ----
?_0642:
    mov ecx, dword [?_5520]
    mov edi, dword [ebp+0CH]
    inc ecx
    cmp edi, ebx
    mov dword [?_5520], ecx
    mov esi, ?_5779
    je ?_0653
    push 58
    push edi
    call ?_3210
    add esp, 8
    cmp eax, ebx
    je ?_0653
    sub eax, edi
    inc eax
    mov esi, eax
    cmp esi, 16
    jl ?_0643
    push edi
    lea eax, [ebp-118H]
    push ?_5140
    push eax
    call ?_3039
    lea ecx, [ebp-118H]
    push ecx
    call ?_0263
    add esp, 16
?_0643: push esi
    lea edx, [ebp-18H]
    push edi
    push edx
    call ?_3188
    mov byte [ebp+esi-18H], bl
    mov esi, ?_5779
    mov eax, esi
    add esp, 12
    test eax, eax
    mov dword [ebp-4H], esi
    jz ?_0651
    jmp ?_0645
?_0644: mov esi, dword [ebp-4H]
?_0645: mov edi, esi
    lea eax, [ebp-18H]
?_0646: mov dl, byte [eax]
    mov cl, dl
    cmp dl, byte [edi]
    jnz ?_0648
    cmp cl, bl
    jz ?_0647
    mov dl, byte [eax+1H]
    mov cl, dl
    cmp dl, byte [edi+1H]
    jnz ?_0648
    add eax, 2
    add edi, 2
    cmp cl, bl
    jnz ?_0646
?_0647: xor eax, eax
    jmp ?_0649
?_0648: sbb eax, eax
    sbb eax, -1
?_0649: cmp eax, ebx
    jz ?_0650
    mov eax, dword [esi+24H]
    mov dword [ebp-8H], esi
    cmp eax, ebx
    mov dword [ebp-4H], eax
    jnz ?_0644
    jmp ?_0651
?_0650: cmp esi, ebx
    jnz ?_0652
?_0651: push 40
    call ?_3109
    mov edx, eax
    lea edi, [ebp-18H]
    or ecx, 0FFFFFFFFH
    xor eax, eax
    add esp, 4
    mov dword [ebp-4H], edx
    repne scasb
    not ecx
    sub edi, ecx
    mov eax, ecx
    mov esi, edi
    mov edi, edx
    shr ecx, 2
    rep movsd
    mov ecx, eax
    and ecx, 03H
    rep movsb
    mov ecx, dword [ebp-8H]
    mov dword [edx+14H], ebx
    mov dword [edx+10H], ebx
    mov dword [edx+1CH], ebx
    mov dword [edx+18H], ebx
    mov dword [edx+20H], ebx
    mov dword [edx+24H], ebx
    mov dword [ecx+24H], edx
?_0652: mov esi, dword [ebp-4H]
    mov edi, dword [ebp+0CH]
?_0653: mov eax, dword [esi+20H]
    inc eax
    mov dword [esi+20H], eax
    mov eax, dword [ebp+8H]
    push eax
    mov dword [ebp-8H], eax
    call ?_3109
    mov edx, eax
    add esp, 4
    cmp edx, ebx
    mov dword [ebp-4H], edx
    jnz ?_0654
    mov edx, dword [ebp+8H]
    lea eax, [ebp-18H]
    push edx
    push edi
    push ?_5139
    push eax
    call ?_3039
    lea ecx, [ebp-18H]
    push ecx
    push 205
    push ?_5141
    call ?_0258
    add esp, 28
    xor eax, eax
    pop edi
    pop esi
    pop ebx
    mov esp, ebp
    pop ebp
    ret
