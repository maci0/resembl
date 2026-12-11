; ---- 1000A570 ----
?_1077:
    sub esp, 672
    push ebx
    push ebp
    push esi
    push edi
    xor ebx, ebx
    mov ebp, ?_5761
?_1078: test byte [ebp], 01H
    je ?_1093
?_1079: push ebp
    call ?_1065
    mov esi, eax
    add esp, 4
    cmp esi, -1
    mov dword [esp+10H], esi
    je ?_1095
    mov eax, dword [ebp]
    test al, 0FFFFFF80H
    je ?_1092
    test al, 02H
    jz ?_1081
    mov cl, byte [ebp+18H]
    lea eax, [ebp+18H]
    cmp cl, 3
    jnz ?_1080
    mov ecx, dword [ebp+4H]
    push eax
    mov dword [ebp+2CH], ecx
    mov edx, dword [ebp]
    and edx, 400H
    push ebp
    neg edx
    sbb edx, edx
    add edx, 2
    mov dword [ebp+30H], edx
    call ?_1110
    add esp, 8
    cmp eax, -1
    je ?_1095
?_1080: mov eax, dword [ebp]
    and al, 7DH
    or ah, 02H
    jmp ?_1090
?_1081: test ah, 02H
    je ?_1083
    push 1
    push ?_5230
    push 1503
    push ?_5209
    call ?_0267
    mov cl, byte [ebp+18H]
    lea eax, [ebp+18H]
    add esp, 16
    cmp cl, 95
    jnz ?_1082
    push eax
    push ebp
    call ?_2300
    add esp, 8
    cmp eax, -1
    je ?_1095
    mov ecx, dword [ebp]
    lea edx, [esp+0B0H]
    push ecx
    push ?_5229
    push edx
    call ?_3039
    lea eax, [esp+0BCH]
    push 1
    push eax
    push 1509
    push ?_5209
    call ?_0267
    add esp, 28
?_1082: mov edx, dword [ebp]
    lea ecx, [esp+0B0H]
    and dl, 7FH
    mov eax, edx
    mov dword [ebp], edx
    push eax
    push ?_5228
    push ecx
    call ?_3039
    lea edx, [esp+0BCH]
    push 1
    push edx
    push 1513
    push ?_5209
    call ?_0267
    add esp, 28
    jmp ?_1091
?_1083: test al, 08H
    je ?_1086
    mov al, byte [ebp+18H]
    cmp al, 8
    jnz ?_1084
    mov edx, dword [ebp+28H]
    mov ecx, 8
    or eax, 0FFFFFFFFH
    mov edi, ?_5757
    mov dword [?_5755], edx
    mov dword [?_5756], 0
    push ?_5227
    push edx
    rep stosd
    call ?_0640
    add esp, 8
    mov dword [?_5758], eax
    jmp ?_1085
?_1084: cmp al, 9
    jnz ?_1085
    mov eax, dword [?_5756]
    mov ecx, dword [?_5758]
    lea esi, [ebp+28H]
    lea edi, [ecx+eax]
    mov ecx, 32
    rep movsd
    mov eax, dword [?_5756]
    mov esi, dword [esp+10H]
    add eax, 128
    mov dword [?_5756], eax
?_1085: mov edx, dword [?_5756]
    mov eax, dword [?_5755]
    cmp edx, eax
    jc ?_1089
    mov eax, dword [ebp]
    and al, 0FFFFFFF7H
    mov dword [ebp], eax
    jmp ?_1089
?_1086: test al, 04H
    jz ?_1087
    push ebx
    lea eax, [esp+1B4H]
    push ?_5226
    push eax
    call ?_3039
    lea ecx, [esp+1BCH]
    push 1
    push ecx
    push 1545
    push ?_5209
    call ?_0267
    mov ecx, dword [ebp]
    lea edx, [esp+30H]
    and cl, 7FH
    push edx
    push ebp
    mov dword [ebp], ecx
    mov byte [esp+38H], 2
    call ?_1110
    add esp, 36
    cmp eax, -1
    je ?_1095
    jmp ?_1091
?_1087: test al, 10H
    mov byte [ebp+1BH], bl
    jz ?_1088
    lea eax, [ebp+18H]
    push eax
    push ebp
    call ?_1105
    add esp, 8
    test eax, eax
    jnz ?_1095
    mov eax, dword [ebp]
    and al, 6FH
    jmp ?_1090
?_1088: lea ecx, [ebp+18H]
    push ecx
    push ebp
    call ?_1105
    add esp, 8
    test eax, eax
    jnz ?_1095
?_1089: mov eax, dword [ebp]
    and al, 7FH
?_1090: mov dword [ebp], eax
?_1091: test byte [ebp], 01H
    jne ?_1079
?_1092: cmp esi, -1
    jz ?_1095
?_1093: add ebp, 2507364
    inc ebx
    cmp ebp, ?_5770
    jl ?_1078
    test byte [?_5770], 01H
    jz ?_1097
?_1094: push ?_5770
    call ?_1065
    add esp, 4
    cmp eax, -1
    jz ?_1097
    mov al, byte [?_5770]
    test al, 0FFFFFF80H
    jnz ?_1096
    test al, 01H
    jnz ?_1094
    pop edi
    pop esi
    pop ebp
    xor eax, eax
    pop ebx
    add esp, 672
    ret
?_1095: pop edi
    pop esi
    pop ebp
    or eax, 0FFFFFFFFH
    pop ebx
    add esp, 672
    ret
?_1096: lea edx, [esp+14H]
    mov byte [esp+14H], 2
    push edx
    push ?_5770
    call ?_1110
    push ?_5770
    call ?_1064
    add esp, 12
?_1097: pop edi
    pop esi
    pop ebp
    xor eax, eax
    pop ebx
    add esp, 672
    ret
    nop
    nop
