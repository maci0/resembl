; ---- 100011FB ----
?_0012:
    mov eax, dword [esp+4H]
    push ebx
    push esi
    mov esi, dword [esp+14H]
    cmp esi, 8
    not eax
    jc ?_0014
    push edi
    mov edi, esi
    shr edi, 3
?_0013: mov edx, eax
    xor ebx, ebx
    mov bl, byte [ecx]
    and edx, 0FFH
    xor edx, ebx
    mov ebx, eax
    shr ebx, 8
    mov eax, dword [?_4882+edx*4]
    sub esi, 8
    xor eax, ebx
    inc ecx
    mov edx, eax
    xor ebx, ebx
    mov bl, byte [ecx]
    and edx, 0FFH
    xor edx, ebx
    xor ebx, ebx
    mov bl, byte [ecx+1H]
    mov edx, dword [?_4882+edx*4]
    shr eax, 8
    xor edx, eax
    inc ecx
    mov eax, edx
    and eax, 0FFH
    xor eax, ebx
    xor ebx, ebx
    mov bl, byte [ecx+1H]
    mov eax, dword [?_4882+eax*4]
    shr edx, 8
    xor eax, edx
    inc ecx
    mov edx, eax
    and edx, 0FFH
    xor edx, ebx
    xor ebx, ebx
    mov bl, byte [ecx+1H]
    mov edx, dword [?_4882+edx*4]
    shr eax, 8
    xor edx, eax
    inc ecx
    mov eax, edx
    and eax, 0FFH
    xor eax, ebx
    xor ebx, ebx
    mov bl, byte [ecx+1H]
    mov eax, dword [?_4882+eax*4]
    shr edx, 8
    xor eax, edx
    inc ecx
    mov edx, eax
    and edx, 0FFH
    xor edx, ebx
    xor ebx, ebx
    mov bl, byte [ecx+1H]
    mov edx, dword [?_4882+edx*4]
    shr eax, 8
    xor edx, eax
    inc ecx
    mov eax, edx
    and eax, 0FFH
    xor eax, ebx
    xor ebx, ebx
    mov bl, byte [ecx+1H]
    mov eax, dword [?_4882+eax*4]
    shr edx, 8
    xor eax, edx
    inc ecx
    mov edx, eax
    and edx, 0FFH
    xor edx, ebx
    shr eax, 8
    mov edx, dword [?_4882+edx*4]
    xor eax, edx
    inc ecx
    dec edi
    jne ?_0013
    pop edi
?_0014: test esi, esi
    jz ?_0016
?_0015: mov edx, eax
    xor ebx, ebx
    mov bl, byte [ecx]
    and edx, 0FFH
    xor edx, ebx
    shr eax, 8
    mov edx, dword [?_4882+edx*4]
    xor eax, edx
    inc ecx
    dec esi
    jnz ?_0015
?_0016: pop esi
    pop ebx
    not eax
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
?_0017: mov eax, dword [esp+1CH]
    push ebx
    push ebp
    xor edx, edx
    xor ebp, ebp
    push esi
    cmp eax, edx
    push edi
    je ?_0026
    mov ecx, dword [?_5058]
    mov al, byte [eax]
    cmp al, byte [ecx]
    jne ?_0026
    cmp dword [esp+30H], 56
    jne ?_0026
    mov edi, dword [esp+14H]
    cmp edi, edx
    jnz ?_0019
?_0018: pop edi
    pop esi
    pop ebp
    mov eax, 4294967294
    pop ebx
    ret
?_0019: mov eax, dword [edi+20H]
    mov dword [edi+18H], edx
    cmp eax, edx
    jnz ?_0020
    mov dword [edi+20H], ?_0950
    mov dword [edi+28H], edx
?_0020: cmp dword [edi+24H], edx
    jnz ?_0021
    mov dword [edi+24H], ?_0951
?_0021: mov ecx, dword [esp+18H]
    cmp ecx, -1
    jnz ?_0022
    mov dword [esp+18H], 6
    mov ecx, dword [esp+18H]
?_0022: mov ebx, dword [esp+20H]
    cmp ebx, edx
    jge ?_0023
    mov ebp, 1
    neg ebx
?_0023: mov eax, dword [esp+24H]
    cmp eax, 1
    jl ?_0018
    cmp eax, 9
    jg ?_0018
    cmp dword [esp+1CH], 8
    jnz ?_0018
    cmp ebx, 8
    jl ?_0018
    cmp ebx, 15
    jg ?_0018
    cmp ecx, edx
    jl ?_0018
    cmp ecx, 9
    jg ?_0018
    mov eax, dword [esp+28H]
    cmp eax, edx
    jl ?_0018
    cmp eax, 2
    jg ?_0018
    mov edx, dword [edi+28H]
    push 5816
    push 1
    push edx
    call near [edi+20H]
    mov esi, eax
    add esp, 12
    test esi, esi
    jnz ?_0024
    pop edi
    pop esi
    pop ebp
    mov eax, 4294967292
    pop ebx
    ret
?_0024: mov dword [edi+1CH], esi
    mov dword [esi+18H], ebp
    mov ebp, 1
    mov ecx, ebx
    shl ebp, cl
    mov dword [esi+28H], ebx
    mov ebx, dword [esp+24H]
    mov dword [esi], edi
    push 2
    lea ecx, [ebx+7H]
    mov dword [esi+48H], ecx
    mov dword [esi+24H], ebp
    lea eax, [ebp-1H]
    push ebp
    mov dword [esi+2CH], eax
    mov eax, 1
    shl eax, cl
    add ecx, 2
    mov dword [esi+44H], eax
    dec eax
    mov dword [esi+4CH], eax
    mov eax, 2863311531
    mul ecx
    shr edx, 1
    mov dword [esi+50H], edx
    mov ecx, dword [edi+28H]
    push ecx
    call near [edi+20H]
    mov edx, dword [esi+24H]
    mov dword [esi+30H], eax
    mov eax, dword [edi+28H]
    push 2
    push edx
    push eax
    call near [edi+20H]
    mov ecx, dword [esi+44H]
    mov dword [esi+38H], eax
    mov edx, dword [edi+28H]
    push 2
    push ecx
    push edx
    call near [edi+20H]
    mov dword [esi+3CH], eax
    lea ecx, [ebx+6H]
    mov eax, 1
    push 4
    shl eax, cl
    mov dword [esi+1694H], eax
    push eax
    mov eax, dword [edi+28H]
    push eax
    call near [edi+20H]
    mov ecx, dword [esi+1694H]
    add esp, 48
    mov dword [esi+8H], eax
    lea edx, [ecx*4]
    mov dword [esi+0CH], edx
    mov edx, dword [esi+30H]
    test edx, edx
    jz ?_0025
    mov edx, dword [esi+38H]
    test edx, edx
    jz ?_0025
    mov edx, dword [esi+3CH]
    test edx, edx
    jz ?_0025
    test eax, eax
    jz ?_0025
    mov edx, ecx
    push edi
    shr edx, 1
    mov byte [esi+1DH], 8
    lea edx, [eax+edx*2]
    lea eax, [eax+ecx*2]
    add ecx, eax
    mov dword [esi+169CH], edx
    mov edx, dword [esp+2CH]
    mov dword [esi+1690H], ecx
    mov ecx, dword [esp+1CH]
    mov dword [esi+80H], edx
    mov dword [esi+7CH], ecx
    call ?_0027
    add esp, 4
    pop edi
    pop esi
    pop ebp
    pop ebx
    ret
?_0025: mov eax, dword [?_5189]
    push edi
    mov dword [edi+18H], eax
    call ?_0058
    add esp, 4
    mov eax, 4294967292
    pop edi
    pop esi
    pop ebp
    pop ebx
    ret
