; ---- 10001021 ----
?_0002:
    push ebx
    mov ebx, dword [esp+18H]
    test ebx, ebx
    jbe ?_0009
    push ebp
?_0003: cmp ebx, 5552
    mov eax, ebx
    jc ?_0004
    mov eax, 5552
?_0004: sub ebx, eax
    cmp eax, 16
    jl ?_0006
    mov ebp, eax
    shr ebp, 4
    mov edx, ebp
    neg edx
    shl edx, 4
    add eax, edx
?_0005: xor edx, edx
    mov dl, byte [esi]
    add esi, 16
    add ecx, edx
    xor edx, edx
    mov dl, byte [esi-0FH]
    add edi, ecx
    add ecx, edx
    xor edx, edx
    mov dl, byte [esi-0EH]
    add edi, ecx
    add ecx, edx
    xor edx, edx
    mov dl, byte [esi-0DH]
    add edi, ecx
    add ecx, edx
    xor edx, edx
    mov dl, byte [esi-0CH]
    add edi, ecx
    add ecx, edx
    xor edx, edx
    mov dl, byte [esi-0BH]
    add edi, ecx
    add ecx, edx
    xor edx, edx
    mov dl, byte [esi-0AH]
    add edi, ecx
    add ecx, edx
    xor edx, edx
    mov dl, byte [esi-9H]
    add edi, ecx
    add ecx, edx
    xor edx, edx
    mov dl, byte [esi-8H]
    add edi, ecx
    add ecx, edx
    xor edx, edx
    mov dl, byte [esi-7H]
    add edi, ecx
    add ecx, edx
    xor edx, edx
    mov dl, byte [esi-6H]
    add edi, ecx
    add ecx, edx
    xor edx, edx
    mov dl, byte [esi-5H]
    add edi, ecx
    add ecx, edx
    xor edx, edx
    mov dl, byte [esi-4H]
    add edi, ecx
    add ecx, edx
    xor edx, edx
    mov dl, byte [esi-3H]
    add edi, ecx
    add ecx, edx
    xor edx, edx
    mov dl, byte [esi-2H]
    add edi, ecx
    add ecx, edx
    xor edx, edx
    mov dl, byte [esi-1H]
    add edi, ecx
    add ecx, edx
    add edi, ecx
    dec ebp
    jne ?_0005
?_0006: test eax, eax
    jz ?_0008
?_0007: xor edx, edx
    mov dl, byte [esi]
    add ecx, edx
    inc esi
    add edi, ecx
    dec eax
    jnz ?_0007
?_0008: mov eax, ecx
    xor edx, edx
    mov ecx, 65521
    div ecx
    mov eax, edi
    mov edi, 65521
    mov ecx, edx
    xor edx, edx
    div edi
    test ebx, ebx
    mov edi, edx
    ja ?_0003
    pop ebp
?_0009: mov eax, edi
    pop ebx
    shl eax, 16
    pop edi
    or eax, ecx
    pop esi
    ret
    nop
    nop
?_0010: sub esp, 36
    push esi
    push 0
    push 2
    push 2
    mov dword [esp+10H], 1
    call WS2_32_Ordinal_23
    mov esi, eax
    lea eax, [esp+4H]
    push 4
    push eax
    push 32
    push 65535
    push esi
    call WS2_32_Ordinal_21
    push 0
    mov word [esp+0CH], 2
    call WS2_32_Ordinal_8
    push 0
    mov dword [esp+10H], eax
    call WS2_32_Ordinal_9
    lea ecx, [esp+8H]
    push 16
    push ecx
    push esi
    mov word [esp+16H], ax
    call WS2_32_Ordinal_2
    push -1
    mov word [esp+1CH], 2
    call WS2_32_Ordinal_8
    mov edx, dword [esp+2CH]
    mov dword [esp+1CH], eax
    push edx
    call WS2_32_Ordinal_9
    mov ecx, dword [esp+30H]
    mov word [esp+1AH], ax
    lea eax, [esp+18H]
    push 16
    push eax
    push 0
    push 106
    push ecx
    push esi
    call WS2_32_Ordinal_20
    push esi
    call WS2_32_Ordinal_3
    push 1
    push ?_5056
    push 335
    push ?_5055
    call ?_0267
    add esp, 16
    pop esi
    add esp, 36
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
    nop
    nop
?_0011: mov ecx, dword [esp+8H]
    test ecx, ecx
    jnz ?_0012
    xor eax, eax
    ret
