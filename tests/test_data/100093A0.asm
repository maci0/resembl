; ---- 100093A0 ----
?_0955:
    sub esp, 484
    push ebx
    push ebp
    push esi
    push edi
    push 260
    push ?_5753
    push 0
    call near [imp_GetModuleFileNameA]
    push 92
    push ?_5753
    call ?_3073
    mov ecx, dword [?_5216]
    add esp, 8
    mov dword [eax], ecx
    mov edx, dword [?_5217]
    push ?_5753
    mov dword [eax+4H], edx
    mov cx, word [?_5218]
    push 7531
    push ?_5215
    push ?_5214
    mov word [eax+8H], cx
    call near [imp_GetPrivateProfileIntA]
    push ?_5753
    push 260
    push ?_5198
    push ?_5213
    push ?_5212
    push ?_5211
    mov dword [?_5775], eax
    mov dword [?_5774], 2
    call near [imp_GetPrivateProfileStringA]
    mov ecx, 26
    lea edi, [esp+148H]
    mov esi, dword [esp+1F8H]
    rep movsd
    movsw
    mov ax, word [esp+14AH]
    cmp ax, 1
    jnz ?_0956
    mov byte [esp+16FH], 0
    mov edx, dword [esp+16EH]
    and edx, 0FFH
    mov dword [?_5774], edx
    jmp ?_0957
?_0956:
    cmp ax, 4
    jnz ?_0957
    mov byte [esp+16FH], 0
    mov eax, dword [esp+16EH]
    and eax, 0FFH
    mov dword [?_5774], eax
?_0957: call ?_1037
    mov ecx, dword [?_5774]
    lea edx, [esp+1B4H]
    push ecx
    push ?_5210
    push edx
    call ?_3039
    lea eax, [esp+1C0H]
    push 1
    push eax
    push 305
    push ?_5209
    call ?_0267
    add esp, 28
    call near [imp_timeGetTime]
    push eax
    call ?_3296
    add esp, 4
    xor ebp, ebp
    xor edi, edi
?_0958: mov eax, dword [?_5526]
    test eax, eax
    jne ?_0972
    xor ebx, ebx
    mov eax, ?_5761
?_0959: cmp dword [eax], 0
    jz ?_0960
    inc ebx
?_0960: add eax, 2507364
    cmp eax, ?_5770
    jl ?_0959
    call ?_1050
    cmp ebx, dword [?_5774]
    jnz ?_0963
    mov edi, 1
    mov eax, ?_5761
?_0961: mov ecx, dword [eax]
    test ecx, ecx
    jz ?_0962
    test ch, 08H
    je ?_0968
?_0962: add eax, 2507364
    cmp eax, ?_5770
    jl ?_0961
    push 1
    push ?_5208
    push 334
    push ?_5209
    call ?_0267
    add esp, 16
?_0963: mov esi, dword [imp_timeGetTime]
    call esi
    sub eax, ebp
    cmp eax, 3000
    ja ?_0964
    test edi, edi
    jz ?_0965
?_0964: lea ecx, [esp+148H]
    mov byte [esp+16FH], bl
    push ecx
    push 12345
    call ?_0010
    add esp, 8
    call esi
    mov ebp, eax
?_0965: call ?_1077
    cmp eax, -1
    jz ?_0969
    call ?_1098
    cmp eax, -1
    jz ?_0970
    mov esi, ?_5761
?_0966: mov eax, dword [esi]
    test ah, 10H
    jz ?_0967
    test ah, 04H
    jnz ?_0971
    push esi
    call ?_1064
    add esp, 4
?_0967: add esi, 2507364
    cmp esi, ?_5770
    jl ?_0966
    push 30
    call near [imp_Sleep]
    test edi, edi
    je ?_0958
    jmp ?_0972
?_0968: xor edi, edi
    jmp ?_0963
?_0969: push 1
    push ?_5207
    push 351
    jmp ?_1035
?_0970: push 1
    push ?_5207
    push 362
    jmp ?_1035
?_0971: push 1
    push ?_5206
    push 374
    jmp ?_1035
?_0972: mov ecx, ?_5761
?_0973: mov eax, dword [ecx]
    test al, 01H
    jz ?_0974
    and ah, 0FFFFFFFDH
    or eax, 4004H
    mov dword [ecx], eax
?_0974: add ecx, 2507364
    cmp ecx, ?_5770
    jl ?_0973
    xor ecx, ecx
    mov eax, ?_5761
?_0975: mov edx, dword [eax]
    test dh, 04H
    jne ?_0981
    add eax, 2507364
    inc ecx
    cmp eax, ?_5770
    jl ?_0975
    call ?_1047
?_0976: push 2000
    call near [imp_Sleep]
    xor edi, edi
    mov esi, ?_5761
    mov bl, 7
    xor ebp, ebp
?_0977: mov eax, dword [esi]
    cmp eax, ebp
    jz ?_0978
    and al, 08H
    lea edx, [esp+10H]
    neg al
    sbb al, al
    push edx
    and al, bl
    push esi
    add al, 2
    mov byte [esp+18H], 4
    mov byte [esp+1BH], -1
    mov dword [esp+1CH], -1
    mov dword [esp+24H], ebp
    mov byte [esp+28H], al
    call ?_1110
    add esp, 8
    cmp eax, -1
    je ?_1036
    lea eax, [esp+10H]
    mov dword [esp+21H], edi
    push eax
    push esi
    mov byte [esp+18H], 32
    mov byte [esp+1BH], -1
    mov dword [esp+1CH], -1
    mov dword [esp+24H], ebp
    mov byte [esp+28H], bl
    inc edi
    call ?_1110
    add esp, 8
    cmp eax, -1
    je ?_1036
?_0978: add esi, 2507364
    cmp esi, ?_5770
    jl ?_0977
    push 1
    push ?_5205
    push 458
    push ?_5209
    call ?_0267
    mov edi, dword [imp_Sleep]
    add esp, 16
?_0979: cmp dword [?_5526], ebp
    jnz ?_0984
    mov esi, 1
    mov eax, ?_5761
?_0980: test byte [eax], 08H
    jnz ?_0982
    add eax, 2507364
    cmp eax, ?_5770
    jl ?_0980
    jmp ?_0983
?_0981: mov eax, ecx
    shl eax, 4
    add eax, ecx
    shl eax, 8
    add eax, ecx
    shl eax, 4
    add eax, ecx
    lea eax, [eax+eax*8]
    or dword [?_5761+eax*4], 08H
    jmp ?_0976
?_0982: xor esi, esi
?_0983: call ?_1077
    cmp eax, -1
    je ?_0987
    call ?_1098
    cmp eax, -1
    je ?_0987
    push 30
    call edi
    cmp esi, ebp
    jz ?_0979
?_0984: call ?_2215
    push 1
    push ?_5204
    push 505
    push ?_5209
    call ?_0267
    mov al, byte [?_5696]
    add esp, 16
    test al, 04H
    jne ?_0994
    push 1
    push ?_5203
    push 511
    push ?_5209
    call ?_0267
    add esp, 16
?_0985: mov esi, 1
    mov ebp, ?_5761
    mov ebx, ?_5757
?_0986: test byte [ebp], 04H
    je ?_0992
    mov eax, dword [ebx]
    cmp eax, -1
    jnz ?_0988
    mov ecx, dword [?_5755]
    lea edx, [esp+10H]
    push edx
    push ebp
    mov byte [esp+18H], 8
    mov byte [esp+1BH], -1
    mov dword [esp+1CH], eax
    mov dword [esp+24H], 0
    mov dword [esp+28H], ecx
    call ?_1110
    add esp, 8
    cmp eax, -1
    je ?_1036
    mov dword [ebx], 0
    jmp ?_0991
?_0987: push 1
    push ?_5207
    push 479
    jmp ?_1035
?_0988: mov ecx, dword [?_5758]
    lea edx, [esp+10H]
    lea edi, [esp+20H]
    mov byte [esp+10H], 9
    lea esi, [eax+ecx]
    mov ecx, 32
    mov byte [esp+13H], -1
    mov dword [esp+14H], -1
    mov dword [esp+1CH], 0
    push edx
    rep movsd
    push ebp
    call ?_1110
    add esp, 8
    cmp eax, -1
    jz ?_0989
    add dword [ebx], 128
    jmp ?_0990
?_0989: push 1
    push ?_5202
    push 552
    push ?_5209
    call ?_0267
    add esp, 16
?_0990: mov eax, dword [ebx]
    mov ecx, dword [?_5755]
    cmp eax, ecx
    jc ?_0991
    mov eax, dword [ebp]
    and al, 0FFFFFFFBH
    mov dword [ebp], eax
?_0991: xor esi, esi
?_0992: add ebx, 4
    add ebp, 2507364
    cmp ebx, ?_5758
    jl ?_0986
    call ?_1077
    cmp eax, -1
    jz ?_0993
    call ?_1098
    cmp eax, -1
    jz ?_0993
    push 30
    call near [imp_Sleep]
    test esi, esi
    je ?_0985
    jmp ?_0997
?_0993: push 1
    push ?_5207
    push 570
    jmp ?_1035
?_0994: mov ecx, ?_5761
?_0995: mov eax, dword [ecx]
    test al, 04H
    jz ?_0996
    and al, 0FFFFFFFBH
    mov dword [ecx], eax
?_0996: add ecx, 2507364
    cmp ecx, ?_5770
    jl ?_0995
?_0997: mov ecx, dword [?_5758]
    push ecx
    call ?_0663
    mov al, byte [?_5696]
    add esp, 4
    xor ebp, ebp
    test al, 04H
    mov dword [?_5758], ebp
    mov dword [?_5755], ebp
    jne ?_1004
    push 1
    push ?_5201
    push 610
    push ?_5209
    call ?_0267
    add esp, 16
    mov ecx, ?_5761
?_0998: mov eax, dword [ecx]
    test al, 01H
    jz ?_0999
    or al, 10H
    mov dword [ecx], eax
?_0999: add ecx, 2507364
    cmp ecx, ?_5770
    jl ?_0998
    mov edi, dword [imp_Sleep]
?_1000: mov esi, 1
    mov eax, ?_5761
?_1001: cmp eax, ?_5770
    jge ?_1003
    test byte [eax], 10H
    jz ?_1002
    xor esi, esi
?_1002: add eax, 2507364
    cmp esi, ebp
    jnz ?_1001
?_1003: call ?_1077
    cmp eax, -1
    je ?_1010
    call ?_1098
    cmp eax, -1
    je ?_1010
    push 30
    call edi
    cmp esi, ebp
    jz ?_1000
?_1004: mov esi, ?_5761
    or edi, 0FFFFFFFFH
?_1005: test byte [esi], 01H
    jz ?_1006
    lea edx, [esp+0ACH]
    mov byte [esp+0ACH], 4
    push edx
    push esi
    mov byte [esp+0B7H], -1
    mov dword [esp+0B8H], edi
    mov dword [esp+0C0H], ebp
    mov byte [esp+0C4H], 4
    call ?_1110
    add esp, 8
    cmp eax, edi
    je ?_1036
?_1006: add esi, 2507364
    cmp esi, ?_5770
    jl ?_1005
    push 1
    push ?_5200
    push 680
    push ?_5209
    call ?_0267
    mov eax, dword [?_5526]
    add esp, 16
    cmp eax, ebp
    jne ?_1033
?_1007: push 30
    call near [imp_Sleep]
    call near [imp_GetTickCount]
    mov ebx, eax
    xor edi, edi
    mov eax, ?_5761
?_1008: mov ecx, dword [eax]
    cmp ecx, ebp
    jz ?_1009
    test cl, 40H
    jnz ?_1011
?_1009: add eax, 2507364
    cmp eax, ?_5770
    jl ?_1008
    jmp ?_1014
?_1010: push 1
    push ?_5207
    push 632
    jmp ?_1035
?_1011: xor edi, edi
    mov eax, ?_5761
?_1012: mov ecx, dword [eax]
    cmp ecx, ebp
    jz ?_1013
    test cl, 40H
    je ?_1022
?_1013: add eax, 2507364
    cmp eax, ?_5770
    jl ?_1012
?_1014: mov esi, ?_5761
?_1015: mov eax, dword [esi]
    cmp eax, ebp
    jz ?_1016
    test al, 40H
    jz ?_1016
    push 1
    push ?_5199
    push 718
    push ?_5209
    call ?_0267
    mov edx, dword [esi]
    lea eax, [esi+264154H]
    and edx, 0FFFFFFBFH
    push eax
    push esi
    mov dword [esi], edx
    call ?_1110
    add esp, 24
    cmp eax, -1
    je ?_1036
?_1016: add esi, 2507364
    cmp esi, ?_5770
    jl ?_1015
?_1017: cmp dword [?_5777], ebp
    jnz ?_1023
    cmp edi, ebp
    jne ?_1032
    mov edx, 1
    mov eax, ?_5761
    mov dword [?_5777], edx
?_1018: mov ecx, dword [eax]
    cmp ecx, ebp
    jz ?_1019
    test cl, 20H
    jnz ?_1019
    xor edx, edx
?_1019: add eax, 2507364
    cmp eax, ?_5770
    jl ?_1018
    cmp edx, ebp
    mov dword [?_5777], edx
    je ?_1032
    mov ecx, ?_5761
?_1020: mov eax, dword [ecx]
    cmp eax, ebp
    jz ?_1021
    and al, 0FFFFFFDFH
    mov dword [ecx], eax
?_1021: add ecx, 2507364
    cmp ecx, ?_5770
    jl ?_1020
    mov dword [?_5760], ebx
    jmp ?_1024
?_1022: mov edi, 1
    jmp ?_1017
?_1023: cmp edi, ebp
    jne ?_1032
    cmp dword [?_5760], ebx
    ja ?_1032
?_1024: push ebp
    push 1
    push ebp
    push ?_5628
    call ?_2373
    add esp, 16
    mov esi, ?_5761
    or ebx, 0FFFFFFFFH
?_1025: cmp dword [esi], ebp
    jz ?_1026
    mov edx, dword [?_5629]
    mov ecx, dword [?_5628]
    mov eax, dword [?_5630]
    mov dword [esp+24H], edx
    lea edx, [esp+10H]
    mov dword [esp+20H], ecx
    mov cx, word [?_5631]
    push edx
    push esi
    mov byte [esp+18H], 30
    mov byte [esp+1BH], -1
    mov dword [esp+1CH], ebx
    mov dword [esp+24H], ebp
    mov dword [esp+30H], eax
    mov word [esp+34H], cx
    call ?_1110
    add esp, 8
    cmp eax, ebx
    je ?_1036
?_1026: add esi, 2507364
    cmp esi, ?_5770
    jl ?_1025
    cmp word [?_5629], 23
    jc ?_1031
    mov edi, 1
    mov esi, ?_5761
?_1027: cmp dword [esi], ebp
    jz ?_1030
    cmp edi, ebp
    mov byte [esp+0ACH], 32
    mov byte [esp+0AFH], -1
    mov dword [esp+0B0H], ebx
    mov dword [esp+0B8H], ebp
    mov byte [esp+0BCH], 2
    jz ?_1028
    mov dword [esp+0BDH], 1
    xor edi, edi
    jmp ?_1029
?_1028: mov dword [esp+0BDH], ebp
?_1029: lea eax, [esp+0ACH]
    push eax
    push esi
    call ?_1110
    add esp, 8
    cmp eax, ebx
    je ?_1036
    mov dword [?_5777], ebp
?_1030: add esi, 2507364
    cmp esi, ?_5770
    jl ?_1027
    mov ebx, dword [?_5628]
    push ebp
    push ebp
    inc ebx
    push 6
    push ?_5628
    mov dword [?_5628], ebx
    call ?_2378
    add esp, 16
?_1031: mov ecx, dword [?_5256]
    mov eax, dword [?_5760]
    add eax, ecx
    mov dword [?_5760], eax
?_1032: call ?_1077
    cmp eax, -1
    jz ?_1034
    call ?_1098
    cmp eax, -1
    jz ?_1034
    call ?_1119
    cmp eax, -1
    jz ?_1036
    cmp dword [?_5526], ebp
    je ?_1007
?_1033: pop edi
    mov dword [?_5526], ebp
    pop esi
    pop ebp
    xor eax, eax
    pop ebx
    add esp, 484
    ret 4
?_1034: push 1
    push ?_5207
    push 840
?_1035: push ?_5209
    call ?_0267
    add esp, 16
?_1036: call ?_1047
    pop edi
    pop esi
    pop ebp
    xor eax, eax
    pop ebx
    add esp, 484
    ret 4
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
    nop
