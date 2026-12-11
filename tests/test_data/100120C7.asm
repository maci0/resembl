; ---- 100120C7 ----
?_2074:
    mov edx, dword [edi]
    mov ebp, dword [ebx+20H]
    mov dword [esp+1CH], 0
    mov eax, dword [?_4928+edx*4]
    test eax, eax
    jle ?_2076
    lea edi, [ebp+14H]
?_2075: push esi
    push 1
    push 4
    push ebp
    call ?_2085
    add esp, 16
    test eax, eax
    jz ?_2073
    push esi
    push 1
    lea eax, [edi-10H]
    push 16
    push eax
    call ?_2085
    add esp, 16
    test eax, eax
    jz ?_2073
    push esi
    push 1
    push 16
    push edi
    call ?_2085
    add esp, 16
    test eax, eax
    jz ?_2073
    push esi
    push 1
    lea ecx, [edi+10H]
    push 5
    push ecx
    call ?_2085
    add esp, 16
    test eax, eax
    jz ?_2073
    push esi
    push 1
    lea edx, [edi+18H]
    push 4
    push edx
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2073
    push esi
    push 1
    lea eax, [edi+1CH]
    push 4
    push eax
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2073
    push esi
    push 1
    lea ecx, [edi+20H]
    push 4
    push ecx
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2073
    push esi
    push 1
    lea edx, [edi+24H]
    push 4
    push edx
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2073
    push esi
    push 1
    lea eax, [edi+28H]
    push 4
    push eax
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2073
    push esi
    push 1
    lea ecx, [edi+2CH]
    push 4
    push ecx
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2073
    mov edx, dword [ebx+4H]
    mov eax, dword [esp+1CH]
    inc eax
    add ebp, 68
    mov ecx, dword [?_4928+edx*4]
    add edi, 68
    cmp eax, ecx
    mov dword [esp+1CH], eax
    jl ?_2075
?_2076: mov eax, dword [esp+10H]
    mov ebx, dword [ebx+1CH]
    add eax, 4
    xor ebp, ebp
    mov ecx, dword [eax]
    mov eax, dword [?_4927+ecx*4]
    test eax, eax
    jle ?_2078
    lea edi, [ebx+8H]
?_2077: push esi
    push 1
    push 4
    push ebx
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2073
    push esi
    push 1
    lea edx, [edi-4H]
    push 4
    push edx
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2073
    push esi
    push 1
    push 2
    push edi
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2073
    push esi
    push 1
    lea eax, [edi+2H]
    push 2
    push eax
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2073
    push esi
    push 1
    lea ecx, [edi+4H]
    push 1
    push ecx
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2073
    push esi
    push 1
    lea edx, [esp+24H]
    push 4
    push edx
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2073
    mov eax, dword [esp+1CH]
    add ebx, 20
    mov ecx, eax
    add edi, 20
    shl ecx, 4
    add ecx, eax
    mov eax, dword [esp+10H]
    inc ebp
    mov edx, dword [eax+20H]
    add eax, 4
    lea ecx, [edx+ecx*4]
    mov dword [edi-0CH], ecx
    mov edx, dword [eax]
    cmp ebp, dword [?_4927+edx*4]
    jl ?_2077
?_2078: pop edi
    pop esi
    pop ebp
    mov eax, 1
    pop ebx
    pop ecx
    ret
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
?_2079: mov eax, dword [esp+4H]
    push ebp
    mov ebp, dword [esp+14H]
    cmp eax, 21
    push esi
    jnz ?_2080
    mov edx, dword [ebp+1CCH]
    mov eax, dword [ebp+4H]
    or dh, 10H
    push eax
    mov dword [ebp+1CCH], edx
    call ?_1220
    jmp ?_2081
?_2080: mov esi, dword [ebp+1CCH]
    mov ecx, dword [ebp+4H]
    or esi, 2000H
    push ecx
    mov dword [ebp+1CCH], esi
    call ?_1223
?_2081: mov dx, word [esp+18H]
    add esp, 4
    mov word [ebp+0AH], dx
    mov dword [esp+14H], ?_5674
    push ebx
    xor ebx, ebx
    push edi
    mov byte [ebp+0CH], bl
?_2082: mov edi, dword [esp+1CH]
    xor esi, esi
    sub edi, ?_5674
?_2083: push 64
    call ?_3022
    sub al, 32
    add esp, 4
    mov byte [?_5674+edi+esi], al
    mov byte [?_5691+edi+esi], bl
    inc esi
    cmp esi, 768
    jl ?_2083
    mov eax, dword [esp+1CH]
    add eax, 768
    cmp eax, ?_5677
    mov dword [esp+1CH], eax
    jl ?_2082
    lea edi, [ebp+5CH]
    mov ecx, 8
    or eax, 0FFFFFFFFH
    mov word [ebp+50H], 32767
    mov dword [ebp+7CH], ebx
    mov byte [ebp+58H], bl
    rep stosd
    mov eax, 1148846080
    mov dword [ebp+170H], ebx
    mov dword [ebp+16CH], ebx
    pop edi
    mov dword [ebp+1CH], eax
    mov dword [ebp+14H], 1065353216
    mov dword [ebp+20H], 1094713344
    mov dword [ebp+10H], 1134886912
    mov dword [ebp+18H], eax
    xor esi, esi
    pop ebx
?_2084: push 42
    call ?_3022
    and eax, 0FFFFH
    add esp, 4
    mov dword [esp+14H], eax
    fild dword [esp+14H]
    fadd dword [?_4939]
    call ?_3298
    mov byte [esi+ebp+80H], al
    inc esi
    cmp esi, 5
    jl ?_2084
    xor ecx, ecx
    mov byte [ebp+0DH], 9
    mov cl, byte [?_5532]
    mov edx, dword [ebp+4H]
    mov eax, ecx
    push 16000000
    shl eax, 6
    sub eax, ecx
    xor ecx, ecx
    lea eax, [eax+eax*2]
    mov cx, word [?_5672+eax*4]
    push ecx
    push edx
    call ?_2564
    push 2
    call ?_3022
    add esp, 16
    mov byte [ebp+2H], 3
    pop esi
    pop ebp
    ret
    nop
    nop
    nop
    nop
    nop
    nop
