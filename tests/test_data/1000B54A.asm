; ---- 1000B54A ----
?_1189:
    push edi
    lea edi, [ebp+ebp*2]
    shl edi, 3
    mov ecx, dword [?_5701+edi]
    push ecx
    call ?_2817
    add esp, 4
    test eax, eax
    jz ?_1195
    mov edx, dword [eax+4H]
    mov ecx, dword [ebx+1H]
    cmp edx, ecx
    jz ?_1195
    mov cl, byte [?_5702+edi]
    mov dl, byte [eax+166H]
    cmp dl, cl
    jnz ?_1190
    mov byte [eax+166H], 0
    jmp ?_1195
?_1190: cmp byte [eax+169H], cl
    jnz ?_1191
    mov byte [eax+169H], 0
    jmp ?_1195
?_1191: cmp cl, 35
    jnz ?_1192
    mov ecx, dword [eax+1CCH]
    and ch, 0FFFFFFFDH
    jmp ?_1194
?_1192: cmp cl, 36
    jnz ?_1193
    mov ecx, dword [eax+1CCH]
    and ch, 0FFFFFFFBH
    jmp ?_1194
?_1193: cmp cl, 37
    jnz ?_1195
    mov ecx, dword [eax+1CCH]
    and ch, 0FFFFFFF7H
?_1194: mov dword [eax+1CCH], ecx
?_1195: test esi, esi
    je ?_1208
    mov al, byte [?_5702+edi]
    cmp al, 27
    ja ?_1211
    mov al, byte [esi+166H]
    mov bl, 4
    test al, al
    jz ?_1198
    xor ecx, ecx
    mov eax, ?_5701
?_1196: mov edx, dword [esp+10H]
    cmp dword [eax], edx
    jz ?_1197
    add eax, 24
    inc ecx
    cmp eax, ?_5736
    jl ?_1196
    jmp ?_1198
?_1197: lea eax, [ecx+ecx*2]
    shl eax, 3
    or ecx, 0FFFFFFFFH
    mov dword [?_5701+eax], ecx
    mov dword [?_5705+eax], ecx
    mov byte [?_5704+eax], bl
    mov dword [?_5703+eax], 0
?_1198: mov cl, byte [?_5702+edi]
    mov eax, ecx
    and eax, 0FFH
    lea edx, [eax+eax*2]
    xor eax, eax
    mov al, byte [esi+166H]
    mov dl, byte [?_5235+edx*8]
    lea eax, [eax+eax*2]
    cmp dl, byte [?_5235+eax*8]
    jc ?_1199
    mov byte [esi+167H], cl
?_1199: mov al, byte [?_5702+edi]
    mov cl, byte [esi+168H]
    cmp cl, al
    mov byte [esi+166H], al
    jnz ?_1200
    mov byte [esi+168H], 0
?_1200: mov al, byte [?_5702+edi]
    cmp al, 15
    jnz ?_1201
    mov eax, dword [esi+1CCH]
    or al, 40H
    jmp ?_1203
?_1201: cmp al, 21
    jnz ?_1202
    mov eax, dword [esi+1CCH]
    or al, 0FFFFFF80H
    jmp ?_1203
?_1202: cmp al, 27
    jnz ?_1204
    mov eax, dword [esi+1CCH]
    or ah, 01H
?_1203: mov dword [esi+1CCH], eax
?_1204: mov dl, byte [?_5702+edi]
    mov eax, edx
    and eax, 0FFH
    lea eax, [eax+eax*2]
    mov ecx, dword [?_5236+eax*8]
    test ecx, ecx
    jz ?_1207
    xor ecx, ecx
    mov eax, ?_5702
?_1205: cmp byte [eax], dl
    jnz ?_1206
    cmp ecx, ebp
    jnz ?_1210
?_1206: add eax, 24
    inc ecx
    cmp eax, ?_5737
    jl ?_1205
?_1207: mov ebx, dword [esp+18H]
?_1208: mov ecx, dword [esp+10H]
    mov dword [?_5701+edi], ecx
    mov edx, dword [ebx+7H]
    mov dword [?_5705+edi], edx
    mov al, byte [ebx+5H]
    mov byte [?_5704+edi], al
    mov al, byte [ebx+5H]
    cmp al, 3
    jnz ?_1209
    mov dword [?_5703+edi], 0
?_1209: pop edi
    pop esi
    pop ebp
    mov eax, 1
    pop ebx
    pop ecx
    ret
?_1210: lea eax, [ecx+ecx*2]
    shl eax, 3
    cmp byte [?_5704+eax], 3
    jnz ?_1207
    mov ecx, dword [?_5703+eax]
    test ecx, ecx
    jz ?_1207
    dec ecx
    test ecx, ecx
    mov dword [?_5703+eax], ecx
    jnz ?_1207
    mov byte [?_5704+eax], bl
    jmp ?_1207
