; ---- 1000159C ----
?_0029:
    mov eax, 4294967294
    pop esi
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
?_0030: push ebx
    mov ebx, dword [esp+8H]
    push ebp
    push esi
    test ebx, ebx
    push edi
    je ?_0053
    mov esi, dword [ebx+1CH]
    test esi, esi
    je ?_0053
    mov ebp, dword [esp+18H]
    cmp ebp, 4
    jg ?_0053
    test ebp, ebp
    jl ?_0053
    mov eax, dword [ebx+0CH]
    test eax, eax
    je ?_0052
    cmp dword [ebx], 0
    jnz ?_0031
    mov eax, dword [ebx+4H]
    test eax, eax
    jne ?_0052
?_0031: mov eax, dword [esi+4H]
    cmp eax, 666
    jnz ?_0032
    cmp ebp, 4
    jne ?_0052
?_0032: mov ecx, dword [ebx+10H]
    test ecx, ecx
    jnz ?_0033
    mov eax, dword [?_5190]
    pop edi
    pop esi
    mov dword [ebx+18H], eax
    pop ebp
    mov eax, 4294967291
    pop ebx
    ret
?_0033: mov ecx, dword [esi+20H]
    cmp eax, 42
    mov dword [esi], ebx
    mov dword [esp+14H], ecx
    mov dword [esi+20H], ebp
    jnz ?_0037
    mov ecx, dword [esi+28H]
    mov eax, dword [esi+7CH]
    shl ecx, 12
    sub ecx, 30720
    dec eax
    sar eax, 1
    cmp eax, 3
    jbe ?_0034
    mov eax, 3
?_0034: shl eax, 6
    or ecx, eax
    mov eax, dword [esi+64H]
    test eax, eax
    jz ?_0035
    or ecx, 20H
?_0035: mov eax, ecx
    xor edx, edx
    mov edi, 31
    mov dword [esi+4H], 113
    div edi
    sub ecx, edx
    add ecx, edi
    push ecx
    push esi
    call ?_0054
    mov eax, dword [esi+64H]
    add esp, 8
    test eax, eax
    jz ?_0036
    mov edx, dword [ebx+30H]
    shr edx, 16
    push edx
    push esi
    call ?_0054
    mov eax, dword [ebx+30H]
    and eax, 0FFFFH
    push eax
    push esi
    call ?_0054
    add esp, 16
?_0036: mov dword [ebx+30H], 1
?_0037: mov eax, dword [esi+14H]
    test eax, eax
    jz ?_0038
    push ebx
    call ?_0055
    mov eax, dword [ebx+10H]
    add esp, 4
    test eax, eax
    jnz ?_0039
    mov dword [esi+20H], -1
    pop edi
    pop esi
    pop ebp
    xor eax, eax
    pop ebx
    ret
?_0038: mov eax, dword [ebx+4H]
    test eax, eax
    jnz ?_0039
    cmp ebp, dword [esp+14H]
    jg ?_0039
    cmp ebp, 4
    jz ?_0039
    mov ecx, dword [?_5190]
    pop edi
    pop esi
    mov dword [ebx+18H], ecx
    pop ebp
    mov eax, 4294967291
    pop ebx
    ret
?_0039: mov eax, dword [esi+4H]
    mov ecx, dword [ebx+4H]
    cmp eax, 666
    jnz ?_0040
    test ecx, ecx
    jz ?_0041
    mov edx, dword [?_5190]
    pop edi
    pop esi
    mov dword [ebx+18H], edx
    pop ebp
    mov eax, 4294967291
    pop ebx
    ret
?_0040: test ecx, ecx
    jnz ?_0042
?_0041: mov ecx, dword [esi+6CH]
    test ecx, ecx
    jnz ?_0042
    test ebp, ebp
    je ?_0047
    cmp eax, 666
    je ?_0047
?_0042: mov eax, dword [esi+7CH]
    push ebp
    push esi
    lea eax, [eax+eax*2]
    call near [?_4887+eax*4]
    add esp, 8
    cmp eax, 2
    jz ?_0043
    cmp eax, 3
    jnz ?_0044
?_0043: mov dword [esi+4H], 666
?_0044: test eax, eax
    je ?_0050
    cmp eax, 2
    je ?_0050
    cmp eax, 1
    jnz ?_0047
    cmp ebp, eax
    jnz ?_0045
    push esi
    call ?_0721
    add esp, 4
    jmp ?_0046
?_0045: push 0
    push 0
    push 0
    push esi
    call ?_0718
    add esp, 16
    cmp ebp, 3
    jnz ?_0046
    mov ecx, dword [esi+44H]
    mov edx, dword [esi+3CH]
    mov word [edx+ecx*2-2H], 0
    mov eax, dword [esi+44H]
    mov edi, dword [esi+3CH]
    lea ecx, [eax+eax-2H]
    xor eax, eax
    mov edx, ecx
    shr ecx, 2
    rep stosd
    mov ecx, edx
    and ecx, ebp
    rep stosb
?_0046: push ebx
    call ?_0055
    mov eax, dword [ebx+10H]
    add esp, 4
    test eax, eax
    jnz ?_0047
    mov dword [esi+20H], -1
    pop edi
    pop esi
    pop ebp
    xor eax, eax
    pop ebx
    ret
?_0047: cmp ebp, 4
    jz ?_0048
    pop edi
    pop esi
    pop ebp
    xor eax, eax
    pop ebx
    ret
?_0048: mov eax, dword [esi+18H]
    test eax, eax
    jz ?_0049
    pop edi
    pop esi
    pop ebp
    mov eax, 1
    pop ebx
    ret
?_0049: mov eax, dword [ebx+30H]
    shr eax, 16
    push eax
    push esi
    call ?_0054
    mov ecx, dword [ebx+30H]
    and ecx, 0FFFFH
    push ecx
    push esi
    call ?_0054
    push ebx
    call ?_0055
    mov ecx, dword [esi+14H]
    add esp, 20
    mov dword [esi+18H], -1
    xor eax, eax
    pop edi
    pop esi
    test ecx, ecx
    pop ebp
    pop ebx
    sete al
    ret
?_0050: mov eax, dword [ebx+10H]
    test eax, eax
    jnz ?_0051
    mov dword [esi+20H], -1
?_0051: pop edi
    pop esi
    pop ebp
    xor eax, eax
    pop ebx
    ret
?_0052: mov edx, dword [?_5188]
    mov dword [ebx+18H], edx
?_0053: pop edi
    pop esi
    pop ebp
    mov eax, 4294967294
    pop ebx
    ret
    nop
    nop
    nop
