; ---- 10001A60 ----
?_0066:
    push ebx
    push ebp
    push esi
    mov esi, dword [esp+10H]
    mov ebx, 65535
    mov eax, dword [esi+0CH]
    add eax, -5
    cmp eax, ebx
    jnc ?_0067
    mov ebx, eax
?_0067: mov ebp, dword [esp+14H]
?_0068: mov eax, dword [esi+6CH]
    cmp eax, 1
    ja ?_0069
    push esi
    call ?_0081
    mov eax, dword [esi+6CH]
    add esp, 4
    test eax, eax
    jnz ?_0069
    test ebp, ebp
    je ?_0080
    test eax, eax
    je ?_0076
?_0069: mov ecx, dword [esi+64H]
    mov dword [esi+6CH], 0
    add ecx, eax
    mov dword [esi+64H], ecx
    mov ecx, dword [esi+54H]
    mov edx, dword [esi+64H]
    lea eax, [ecx+ebx]
    jz ?_0070
    cmp edx, eax
    jc ?_0073
?_0070: sub edx, eax
    mov dword [esi+64H], eax
    test ecx, ecx
    mov dword [esi+6CH], edx
    jl ?_0071
    mov edx, dword [esi+30H]
    add edx, ecx
    jmp ?_0072
?_0071: xor edx, edx
?_0072: sub eax, ecx
    push 0
    push eax
    push edx
    push esi
    call ?_0731
    mov ecx, dword [esi]
    mov eax, dword [esi+64H]
    push ecx
    mov dword [esi+54H], eax
    call ?_0055
    mov edx, dword [esi]
    add esp, 20
    mov eax, dword [edx+10H]
    test eax, eax
    je ?_0080
?_0073: mov ecx, dword [esi+54H]
    mov edx, dword [esi+64H]
    mov eax, dword [esi+24H]
    sub edx, ecx
    sub eax, 262
    cmp edx, eax
    jc ?_0068
    test ecx, ecx
    jl ?_0074
    mov eax, dword [esi+30H]
    add eax, ecx
    jmp ?_0075
?_0074: xor eax, eax
?_0075: push 0
    push edx
    push eax
    push esi
    call ?_0731
    mov edx, dword [esi]
    mov ecx, dword [esi+64H]
    push edx
    mov dword [esi+54H], ecx
    call ?_0055
    mov eax, dword [esi]
    add esp, 20
    mov ecx, dword [eax+10H]
    test ecx, ecx
    jz ?_0080
    jmp ?_0068
?_0076: mov ecx, dword [esi+54H]
    test ecx, ecx
    jl ?_0077
    mov eax, dword [esi+30H]
    add eax, ecx
    jmp ?_0078
?_0077: xor eax, eax
?_0078: xor edx, edx
    cmp ebp, 4
    sete dl
    push edx
    mov edx, dword [esi+64H]
    sub edx, ecx
    push edx
    push eax
    push esi
    call ?_0731
    mov ecx, dword [esi]
    mov eax, dword [esi+64H]
    push ecx
    mov dword [esi+54H], eax
    call ?_0055
    mov edx, dword [esi]
    add esp, 20
    mov eax, dword [edx+10H]
    test eax, eax
    jnz ?_0079
    xor eax, eax
    cmp ebp, 4
    setne al
    dec eax
    pop esi
    pop ebp
    and eax, 02H
    pop ebx
    ret
?_0079: mov eax, ebp
    pop esi
    sub eax, 4
    pop ebp
    neg eax
    sbb eax, eax
    pop ebx
    and al, 0FFFFFFFEH
    add eax, 3
    ret
