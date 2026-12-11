; ---- 1001A49A ----
?_3064:
    push esi
    mov esi, dword [esp+8H]
    push edi
    mov eax, dword [esi+0CH]
    test al, 0FFFFFF83H
    jz ?_3069
    mov edi, dword [esp+14H]
    test edi, edi
    jz ?_3065
    cmp edi, 1
    jz ?_3065
    cmp edi, 2
    jnz ?_3069
?_3065: and al, 0FFFFFFEFH
    cmp edi, 1
    mov dword [esi+0CH], eax
    jnz ?_3066
    push esi
    call ?_3043
    add dword [esp+14H], eax
    pop ecx
    xor edi, edi
?_3066: push esi
    call ?_3174
    mov eax, dword [esi+0CH]
    pop ecx
    test al, 0FFFFFF80H
    jz ?_3067
    and al, 0FFFFFFFCH
    mov dword [esi+0CH], eax
    jmp ?_3068
?_3067: test al, 01H
    jz ?_3068
    test al, 08H
    jz ?_3068
    test ah, 04H
    jnz ?_3068
    mov dword [esi+18H], 512
?_3068: push edi
    push dword [esp+14H]
    push dword [esi+10H]
    call ?_3575
    add esp, 12
    xor ecx, ecx
    cmp eax, -1
    setne cl
    dec ecx
    mov eax, ecx
    jmp ?_3070
?_3069: call ?_3107
    mov dword [eax], 22
    or eax, 0FFFFFFFFH
?_3070: pop edi
    pop esi
    ret
